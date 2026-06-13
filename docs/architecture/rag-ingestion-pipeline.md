# RAG Ingestion Pipeline — Architecture Document

## Document Metadata

| Field | Value |
|---|---|
| Generated | 2026-06-13 |
| Repository Commit | `2a0110b3428019736a9537071a6f9e3c64eeb52f` |
| Analysis Scope | Full ingestion path: HTTP request → document retrievable via FAISS |
| Source | Graphify knowledge graph + direct source code verification |
| Version | v1.0 |

---

## Changelog

| Version | Date | Author | Notes |
|---|---|---|---|
| v1.0 | 2026-06-13 | Graphify analysis | Initial production-grade pipeline document |

---

## Pipeline Overview

The ingestion pipeline spans two execution contexts:

- **API Layer** (Steps 1–7): Synchronous FastAPI request handler. Returns immediately after enqueueing.
- **Worker Layer** (Steps 8–20): Async background worker processing the job from the Redis queue.

A document becomes retrievable only after Step 20 (FAISS index persisted and job status = COMPLETED).

---

## Step 1 — HTTP Request Reception

**Component**: `CorrelationIDMiddleware`
**File**: [`app/api/middleware/correlation.py`](../../app/api/middleware/correlation.py)

**Responsibility**: Every inbound HTTP request is assigned a correlation ID before any handler runs. If the client provides `X-Correlation-ID`, it is reused; otherwise a new UUID v4 is generated. The ID is stored in a Python `ContextVar` (`_correlation_id_var`) scoped to the async task.

**Inputs**: HTTP request headers (optional `X-Correlation-ID`)
**Outputs**: `_correlation_id_var` populated; `X-Correlation-ID` echoed in response header

**Observability**: The correlation ID is auto-injected into every subsequent structlog event via the `_add_correlation_id` processor — no explicit pass-through required.

---

## Step 2 — Route Handler Entry

**Component**: `ingest_document` route
**File**: [`app/api/routes/ingest.py`](../../app/api/routes/ingest.py)

**Responsibility**: Reads file bytes from `UploadFile`. Validates non-empty content (raises HTTP 400 on empty). Delegates to `IngestionService`. Maps result to `IngestResponse`.

**Inputs**: `UploadFile` (multipart/form-data), SQLAlchemy `AsyncSession` (injected via `Depends`)
**Outputs**: `IngestResponse { job_id, status: "accepted"|"duplicate", duplicate: bool, message }`

**Failure Points**:
- Empty file → immediate HTTP 400, no downstream effect
- `IngestionService` exceptions propagate as HTTP 500

---

## Step 3 — Content Hash Computation

**Component**: `IngestionService.ingest_document`
**File**: [`app/ingestion/service.py`](../../app/ingestion/service.py)

**Responsibility**: Computes a SHA-256 hex digest over the raw file bytes. This hash is the universal idempotency key — all deduplication downstream is anchored to it.

**Inputs**: `content: bytes`
**Outputs**: `content_hash: str` (SHA-256 hex, 64 chars)

**Key Invariant**: Identical bytes → identical hash. File rename or re-upload does not change the hash.

---

## Step 4 — Layer 1 Idempotency Check (Redis)

**Component**: `get_idempotency`
**File**: [`app/cache/idempotency.py`](../../app/cache/idempotency.py)

**Responsibility**: Fast-path duplicate detection. Issues `GET rag:idem:{content_hash}` against Redis. If a value exists and is not `"pending"`, the document was already accepted — return the existing `job_id` immediately without touching the database.

**Redis Key**: `rag:idem:{content_hash}`
**Redis Op**: `GET`
**TTL**: 7 days (604,800 seconds)

**Inputs**: `content_hash`
**Outputs**: `existing_job_id: str | None`

**Failure Points**:
- Redis unavailable → `ConnectionError` → propagates as HTTP 500
- Redis returns `"pending"` (sentinel) → falls through to Layer 2 check (DB)

**Observability**: `duplicate_document_detected` log event emitted on cache hit.

---

## Step 5 — Layer 2 Idempotency Check (PostgreSQL)

**Component**: `DocumentRepository.get_by_content_hash`
**File**: [`app/db/repositories/document.py`](../../app/db/repositories/document.py)

**Responsibility**: If Redis cache missed, query PostgreSQL `documents` table on the unique `content_hash` index. If a document row already exists, fetch its associated `IngestionJob` records and return the first job's ID.

**DB Table**: `documents` (unique index on `content_hash`)
**DB Op**: `SELECT WHERE content_hash = ?`

**Inputs**: `content_hash`
**Outputs**: `Document | None`, then `list[IngestionJob]`

**Note**: This guard catches the case where the Redis TTL expired but the document was already fully processed.

---

## Step 6 — Document and Job Record Creation

**Component**: `DocumentRepository.create`, `IngestionJobRepository.create`
**Files**: [`app/db/repositories/document.py`](../../app/db/repositories/document.py), [`app/db/repositories/ingestion_job.py`](../../app/db/repositories/ingestion_job.py)

**Responsibility**: Create two rows in a single database transaction:
1. `documents` row: `id` (UUID), `content_hash`, `filename`, `mime_type`, `total_chunks=0`
2. `ingestion_jobs` row: `id` (UUID), `document_id`, `status=PENDING`, `correlation_id`

Both `create()` calls use `flush()` (not `commit()`), so IDs are available immediately but the transaction is not yet committed.

**DB Write 1**: `INSERT INTO documents ...` + flush
**DB Write 2**: `INSERT INTO ingestion_jobs ...` + flush
**DB Write 3**: `session.commit()` — atomically persists both rows

**Inputs**: `content_hash`, `filename`, `mime_type`, `correlation_id`
**Outputs**: `Document`, `IngestionJob` with stable UUIDs

**Failure Points**:
- Unique constraint violation on `documents.content_hash` (race condition between Steps 5 and 6) → `IntegrityError` propagates as HTTP 500. Not handled gracefully — architectural gap.

---

## Step 7 — Redis Idempotency Key Write + Queue Enqueue

**Component**: `check_and_set_idempotency`, `enqueue_ingestion_job`
**Files**: [`app/cache/idempotency.py`](../../app/cache/idempotency.py), [`app/workers/queue.py`](../../app/workers/queue.py)

**Responsibility**: Two sequential Redis operations after the database commit:
1. `SETEX rag:idem:{content_hash} 604800 {job_id}` — write idempotency key (7-day TTL)
2. `RPUSH rag:queue:ingestion {json_payload}` — enqueue job

**Redis Ops**: `SETEX`, `RPUSH`
**Queue Key**: `rag:queue:ingestion`
**Payload**: `{ "job_id": str, "content": str, "document_id": str }`

**Inputs**: `content_hash`, `job_id`, raw document content (as UTF-8 string), `document_id`
**Outputs**: `IngestResponse` returned to caller with `status="accepted"`

**Critical Risk**: Full document content is serialized into the Redis queue payload. No size guard. Large documents can exceed Redis memory or `maxmemory` limits silently.

**Failure Points**:
- `check_and_set_idempotency` fails: idempotency key never written, but document + job rows are already committed. Re-upload will hit Layer 2 DB check correctly.
- `RPUSH` fails: job row exists in DB with `status=PENDING` but no worker will ever process it — **orphaned job**. No recovery mechanism in the current implementation.

**API Layer ends here. The HTTP response is returned. The worker picks up asynchronously.**

---

## Step 8 — Worker Loop / Job Dequeue

**Component**: `run_worker`, `dequeue_ingestion_job`
**File**: [`app/workers/ingestion_worker.py`](../../app/workers/ingestion_worker.py), [`app/workers/queue.py`](../../app/workers/queue.py)

**Responsibility**: The worker runs an infinite loop calling `BLPOP rag:queue:ingestion timeout=5`. On job receipt, calls `process_ingestion_job`.

**Redis Op**: `BLPOP rag:queue:ingestion 5`
**Timeout**: 5 seconds (loop continues if no job)

**Inputs**: Redis queue
**Outputs**: `{ job_id, content, document_id }` dict

**Observability**: `worker_started` log event on startup.

---

## Step 9 — Distributed Lease Acquisition

**Component**: `acquire_job_lease`
**File**: [`app/workers/queue.py`](../../app/workers/queue.py)

**Responsibility**: Before any processing, acquire an exclusive Redis lease using `SET NX EX`. This prevents two worker instances from processing the same job concurrently (e.g., after a retry re-enqueue).

**Redis Op**: `SET rag:lease:{job_id} 1 NX EX 360`
**Lease TTL**: 360 seconds

**Inputs**: `job_id`
**Outputs**: `bool` — `True` if lease acquired, `False` if already held

**Failure Points**:
- Lease already held → log `job_lease_already_held`, return immediately (job dropped silently from this worker iteration).
- Lease TTL (360s) can expire before job completion if `JOB_TIMEOUT_SECONDS` (300s) + processing overhead exceeds 360s under load.

---

## Step 10 — Job Record Fetch + Correlation ID Restore

**Component**: `IngestionJobRepository.get_by_id`
**File**: [`app/db/repositories/ingestion_job.py`](../../app/db/repositories/ingestion_job.py)

**Responsibility**: Fetches the `IngestionJob` row from PostgreSQL to access the persisted `correlation_id`. Restores it into `_correlation_id_var` so all subsequent worker log events carry the same trace ID as the API request.

**DB Op**: `SELECT FROM ingestion_jobs WHERE id = ?`
**ContextVar**: `_correlation_id_var.set(job.correlation_id)`

**Inputs**: `job_id`
**Outputs**: `IngestionJob` object

**Failure Points**:
- `job is None` → log error, release lease, return. No status update written. Document remains in limbo with `status=PENDING`.

**Observability**: Correlation ID restored here — all subsequent logs are cross-referenced back to the originating HTTP request.

---

## Step 11 — Job Status → PROCESSING

**Component**: `IngestionJobRepository.update_status`
**File**: [`app/db/repositories/ingestion_job.py`](../../app/db/repositories/ingestion_job.py)

**Responsibility**: Sets `ingestion_jobs.status = 'PROCESSING'` and commits.

**DB Write**: `UPDATE ingestion_jobs SET status='PROCESSING' ... WHERE id=?` + `session.commit()`

**Inputs**: `IngestionJob` object
**Outputs**: Committed row in PostgreSQL

**Note**: This is the first of four explicit `session.commit()` calls in the worker.

---

## Step 12 — Embedding Provider Instantiation

**Component**: `create_embedding_provider`, `EmbeddingService.__init__`
**Files**: [`app/embeddings/factory.py`](../../app/embeddings/factory.py), [`app/embeddings/service.py`](../../app/embeddings/service.py)

**Responsibility**: Reads `settings.embedding_provider` (default: `"openai"`). Constructs `OpenAIEmbeddingProvider` which initializes `AsyncOpenAI` client. Wraps it in `EmbeddingService`.

**Config Used**:
- `openai_embedding_model`: `"text-embedding-3-small"`
- `openai_embedding_version`: `"v1"`
- `openai_embedding_dimension`: `1536`

**Inputs**: Settings / environment variables
**Outputs**: `EmbeddingService` instance with `model_version="v1"`, `dimension=1536`

**Failure Points**:
- `openai_api_key` is empty string by default. `AsyncOpenAI` client is constructed but API calls will fail at Step 14. **Current blocker for E2E testing.**

---

## Step 13 — Deterministic Text Chunking

**Component**: `chunk_text`
**File**: [`app/ingestion/chunker.py`](../../app/ingestion/chunker.py)

**Responsibility**: Splits document content into overlapping fixed-size chunks. Pure function — identical input always produces identical output.

**Algorithm**:
- `CHUNK_SIZE = 1000` characters
- `CHUNK_OVERLAP = 200` characters
- `start` advances by `CHUNK_SIZE - CHUNK_OVERLAP = 800` characters per iteration
- Each chunk computes its own SHA-256 content hash
- Returns `list[TextChunk]` (frozen dataclass: `chunk_index`, `content`, `content_hash`, `start_char`, `end_char`)

**Inputs**: `content: str` (full document text)
**Outputs**: `list[TextChunk]`

**DB Write**: `UPDATE documents SET total_chunks = {len(chunks)}` + `flush()` (commit deferred)

**Invariants**:
- Empty string → empty list (no chunks created)
- Final chunk may be shorter than `CHUNK_SIZE`
- No randomness — same text always yields same chunk boundaries and same hashes

---

## Step 14 — Per-Chunk: Embedding Cache Lookup

**Component**: `EmbeddingService.embed_text`, `get_cached_embedding`
**Files**: [`app/embeddings/service.py`](../../app/embeddings/service.py), [`app/cache/embedding_cache.py`](../../app/cache/embedding_cache.py)

**Responsibility**: For each chunk, compute `SHA-256(chunk.content)` and issue `GET rag:emb:{model_version}:{content_hash}`. If a hit, deserialize binary floats and return immediately — skipping the OpenAI API call.

**Redis Op**: `GET rag:emb:v1:{chunk_content_hash}`
**Encoding**: `struct.unpack("{N}f", data)` → `list[float]`

**Inputs**: `chunk.content`, `model_version="v1"`
**Outputs**: `list[float]` (1536 floats) or `None`

**Observability**: `embedding_cache_hit` (debug) or `embedding_cache_miss` (info) per chunk.

---

## Step 15 — Per-Chunk: OpenAI Embedding Generation (Cache Miss Only)

**Component**: `OpenAIEmbeddingProvider._embed_batch_with_retry`
**File**: [`app/embeddings/providers/openai.py`](../../app/embeddings/providers/openai.py)

**Responsibility**: On cache miss, call `AsyncOpenAI.embeddings.create(model="text-embedding-3-small", input=[chunk_text])`. Batches up to 100 texts per API call (single chunk per call in the worker's per-chunk loop). Retries on `RateLimitError` with exponential backoff.

**Retry Logic**:
- Max attempts: 3
- Delays: 1s, 2s, 4s (exponential, `base=2`, `RETRY_BASE_DELAY=1.0`)
- Exhausted retries → raises `TransientEmbeddingError`
- Any other exception → raises `TransientEmbeddingError` immediately (wraps all API errors as transient)

**Inputs**: `[chunk.content]`
**Outputs**: `list[list[float]]` (one embedding vector per input text)

**Failure Points**:
- `RateLimitError` → retried up to 3 times, then `TransientEmbeddingError` → worker retries whole job
- Non-rate-limit `Exception` → also wrapped as `TransientEmbeddingError` → worker retries whole job
- Empty API key → `AuthenticationError` at runtime, wrapped as `TransientEmbeddingError`

**Observability**: `embedding_rate_limited` log with attempt number and delay.

---

## Step 16 — Per-Chunk: Embedding Cache Write

**Component**: `cache_embedding`
**File**: [`app/cache/embedding_cache.py`](../../app/cache/embedding_cache.py)

**Responsibility**: After a successful OpenAI call, serialize the embedding vector as binary (`struct.pack("{N}f", *embedding)`) and store with a 30-day TTL.

**Redis Op**: `SETEX rag:emb:v1:{chunk_content_hash} 2592000 {binary_floats}`
**TTL**: 30 days (2,592,000 seconds)

**Inputs**: `chunk.content_hash`, `model_version`, `embedding: list[float]`
**Outputs**: Redis key written

**Note**: Cache key includes `model_version` — upgrading the embedding model version automatically bypasses stale cached embeddings.

---

## Step 17 — Per-Chunk: PostgreSQL Chunk Record Creation

**Component**: `ChunkRepository.create`
**File**: [`app/db/repositories/chunk.py`](../../app/db/repositories/chunk.py)

**Responsibility**: Insert a `chunks` row with `faiss_index_id=NULL` (not yet assigned). Uses `flush()` to get the UUID back without committing.

**DB Write**: `INSERT INTO chunks (document_id, chunk_index, content, content_hash, embedding_model_version, embedding_vector, faiss_index_id=NULL) ...` + `flush()`

**Schema**:
- `id: UUID` (auto-generated)
- `document_id: UUID` (FK → documents)
- `chunk_index: int`
- `content: str`
- `content_hash: str` (SHA-256)
- `embedding_model_version: str`
- `embedding_vector: bytes | None` (serialized floats — set to `None` initially, updated in Step 18)
- `faiss_index_id: int | None` (NULL until Step 18)

**Inputs**: All chunk metadata + serialized embedding bytes
**Outputs**: `Chunk` ORM object with UUID

---

## Step 18 — Per-Chunk: FAISS Vector Insertion

**Component**: `FAISSManager.add_vectors`
**File**: [`app/retrieval/faiss_manager.py`](../../app/retrieval/faiss_manager.py)

**Responsibility**: Acquires `_write_lock` (threading.Lock), assigns the next sequential integer ID (`_next_id`), calls `IndexIDMap.add_with_ids(vector, [id])`, increments `_next_id`, and if `faiss_persist_after_writes=True` calls `_persist()`.

**FAISS Index Type**: `IndexIDMap(IndexFlatL2(1536))` — exact L2 search with custom integer IDs
**ID Scheme**: Sequential in-memory counter starting from `_next_id` (initialized from `index.ntotal` on load)
**Persistence**: Atomic write via `.tmp` rename (`faiss_indexes/v1/index.faiss.tmp` → `faiss_indexes/v1/index.faiss`)

**Inputs**: `np.ndarray` shape `(1, 1536)`, dtype `float32`
**Outputs**: `faiss_index_id: int` (the assigned sequential ID)

**Failure Points**:
- FAISS exception → caught by `try/except` in worker, logs `faiss_add_failed` (warning), **continues** — chunk row is written without `faiss_index_id`. Document chunk is in PostgreSQL but NOT in FAISS. **Silent data inconsistency.**
- `_next_id` is in-memory only. Process restart resets it from `index.ntotal`, which is correct *if* the persisted index is current. If `faiss_persist_after_writes=False`, in-flight vectors are lost on crash.

**DB Write**: `UPDATE chunks SET faiss_index_id={id}, embedding_vector={bytes}` + `flush()` (via `chunk_repo.update_embedding`)

---

## Step 19 — Batch Commit: All Chunks

**Component**: `session.commit()` in `process_ingestion_job`
**File**: [`app/workers/ingestion_worker.py`](../../app/workers/ingestion_worker.py) (line 98)

**Responsibility**: After the per-chunk loop completes, commits all pending chunk inserts and the `document.total_chunks` update in one transaction.

**DB Write**: Commits all `chunks` inserts and `documents.total_chunks` update atomically.

**Failure Points**:
- If commit fails after some FAISS vectors have been added: PostgreSQL rolls back, but FAISS vectors remain in the index. **FAISS and PostgreSQL diverge** — no rollback mechanism for FAISS.

---

## Step 20 — Job Status → COMPLETED

**Component**: `IngestionJobRepository.update_status`
**File**: [`app/db/repositories/ingestion_job.py`](../../app/db/repositories/ingestion_job.py)

**Responsibility**: Sets `ingestion_jobs.status = 'COMPLETED'` and `completed_at = now_utc()`. Final `session.commit()` persists this.

**DB Write**: `UPDATE ingestion_jobs SET status='COMPLETED', completed_at=... WHERE id=?` + `session.commit()`

**Observability**: `job_completed` log event with `job_id` and `chunks` count.

**Document is now retrievable.** FAISS contains all vectors. PostgreSQL contains all chunk metadata with `faiss_index_id` values. A query can now match vectors and resolve them back to chunk content.

---

## Mermaid Sequence Diagram

```mermaid
sequenceDiagram
    participant Client
    participant Middleware as CorrelationIDMiddleware
    participant Route as POST /ingest
    participant Service as IngestionService
    participant Redis
    participant PG as PostgreSQL
    participant Queue as Redis Queue
    participant Worker as IngestionWorker
    participant OpenAI
    participant FAISS

    Client->>Middleware: POST /ingest (multipart)
    Middleware->>Middleware: Set X-Correlation-ID in ContextVar
    Middleware->>Route: Forward request

    Route->>Route: Read bytes, validate non-empty
    Route->>Service: ingest_document(content, filename, mime_type)

    Service->>Service: SHA-256(content) → content_hash
    Service->>Redis: GET rag:idem:{content_hash}
    alt Cache Hit (duplicate)
        Redis-->>Service: existing_job_id
        Service-->>Route: {job_id, duplicate=True}
        Route-->>Client: 200 {status="duplicate"}
    else Cache Miss
        Redis-->>Service: None
        Service->>PG: SELECT documents WHERE content_hash=?
        alt DB Hit (duplicate)
            PG-->>Service: existing Document + Jobs
            Service-->>Route: {job_id, duplicate=True}
            Route-->>Client: 200 {status="duplicate"}
        else New Document
            PG-->>Service: None
            Service->>PG: INSERT documents + INSERT ingestion_jobs (flush)
            Service->>PG: COMMIT
            Service->>Redis: SETEX rag:idem:{hash} 604800 {job_id}
            Service->>Queue: RPUSH rag:queue:ingestion {payload}
            Service-->>Route: {job_id, duplicate=False}
            Route-->>Client: 200 {status="accepted", job_id}
        end
    end

    Note over Worker,FAISS: Async background processing

    Worker->>Queue: BLPOP rag:queue:ingestion timeout=5
    Queue-->>Worker: {job_id, content, document_id}
    Worker->>Redis: SET rag:lease:{job_id} 1 NX EX 360
    alt Lease Acquired
        Worker->>PG: SELECT ingestion_jobs WHERE id=?
        Worker->>Worker: Restore correlation_id to ContextVar
        Worker->>PG: UPDATE status=PROCESSING + COMMIT

        Worker->>Worker: chunk_text(content) → list[TextChunk]
        Worker->>PG: UPDATE documents SET total_chunks=N (flush)

        loop Per Chunk (i = 0..N-1)
            Worker->>Worker: Check elapsed > 300s timeout
            Worker->>Redis: GET rag:emb:v1:{chunk_hash}
            alt Embedding Cache Hit
                Redis-->>Worker: binary floats
            else Cache Miss
                Worker->>OpenAI: embeddings.create(model, [chunk_text])
                alt RateLimitError (up to 3 retries)
                    OpenAI-->>Worker: RateLimitError
                    Worker->>Worker: sleep(1s/2s/4s)
                end
                OpenAI-->>Worker: embedding vector [1536 floats]
                Worker->>Redis: SETEX rag:emb:v1:{hash} 2592000 {binary}
            end
            Worker->>PG: INSERT chunks (faiss_index_id=NULL, flush)
            Worker->>FAISS: add_with_ids([vector], [next_id])
            FAISS->>FAISS: persist index to disk (atomic .tmp rename)
            Worker->>PG: UPDATE chunks SET faiss_index_id={id} (flush)
        end

        Worker->>PG: COMMIT (all chunks + total_chunks)
        Worker->>PG: UPDATE status=COMPLETED + COMMIT
        Worker->>Redis: DEL rag:lease:{job_id}

    else Lease Already Held
        Worker->>Worker: Log warning, return (no-op)
    end
```

---

## Mermaid Component Diagram

```mermaid
graph TB
    subgraph API["API Layer (FastAPI)"]
        MW[CorrelationIDMiddleware<br/>correlation.py]
        RT[POST /ingest<br/>routes/ingest.py]
        SVC[IngestionService<br/>ingestion/service.py]
    end

    subgraph Cache["Cache Layer (Redis)"]
        IDEM[IdempotencyCache<br/>cache/idempotency.py<br/>rag:idem:{hash} TTL=7d]
        EMBCACHE[EmbeddingCache<br/>cache/embedding_cache.py<br/>rag:emb:{ver}:{hash} TTL=30d]
        QUEUE[JobQueue<br/>workers/queue.py<br/>rag:queue:ingestion]
        LEASE[DistributedLease<br/>workers/queue.py<br/>rag:lease:{job_id} TTL=360s]
    end

    subgraph Worker["Worker Layer"]
        WRK[IngestionWorker<br/>workers/ingestion_worker.py]
        CLF[ErrorClassifier<br/>workers/failure_classifier.py]
    end

    subgraph Chunking["Ingestion Processing"]
        CHK[Chunker<br/>ingestion/chunker.py<br/>CHUNK_SIZE=1000 OVERLAP=200]
    end

    subgraph Embedding["Embedding Layer"]
        EMBS[EmbeddingService<br/>embeddings/service.py]
        FAC[EmbeddingFactory<br/>embeddings/factory.py]
        OAI[OpenAIProvider<br/>embeddings/providers/openai.py<br/>text-embedding-3-small v1]
    end

    subgraph Storage["Storage Layer"]
        subgraph PG["PostgreSQL"]
            DOCR[DocumentRepository<br/>db/repositories/document.py]
            JOBR[IngestionJobRepository<br/>db/repositories/ingestion_job.py]
            CHKR[ChunkRepository<br/>db/repositories/chunk.py]
        end
        subgraph FAISSSTORE["FAISS (Local Disk)"]
            FM[FAISSManager<br/>retrieval/faiss_manager.py<br/>IndexIDMap+IndexFlatL2]
        end
    end

    MW --> RT
    RT --> SVC
    SVC --> IDEM
    SVC --> DOCR
    SVC --> JOBR
    SVC --> QUEUE

    QUEUE --> WRK
    WRK --> LEASE
    WRK --> JOBR
    WRK --> CHK
    WRK --> EMBS
    WRK --> CHKR
    WRK --> FM
    WRK --> CLF

    EMBS --> EMBCACHE
    EMBS --> FAC
    FAC --> OAI

    CHKR --> PG
    DOCR --> PG
    JOBR --> PG
```

---

## Database Interactions

| Step | Table | Operation | Commit | Notes |
|---|---|---|---|---|
| 6 | `documents` | INSERT | flush only | `total_chunks=0` initially |
| 6 | `ingestion_jobs` | INSERT | flush only | `status=PENDING` |
| 6 | — | COMMIT | yes | Atomically persists document + job |
| 10 | `ingestion_jobs` | SELECT | read-only | Fetch job + restore correlation_id |
| 11 | `ingestion_jobs` | UPDATE status=PROCESSING | yes (commit) | Commit 1 in worker |
| 13 | `documents` | UPDATE total_chunks | flush only | Commit deferred to Step 19 |
| 17 | `chunks` | INSERT (per chunk) | flush only | `faiss_index_id=NULL` initially |
| 18 | `chunks` | UPDATE faiss_index_id + embedding_vector | flush only | After FAISS add |
| 19 | — | COMMIT | yes | Commit 2 in worker: all chunks + total_chunks |
| 20 | `ingestion_jobs` | UPDATE status=COMPLETED + completed_at | yes (commit) | Commit 3 in worker |

**Repository Pattern Note**: All `create()` and `update_*()` calls in repositories use `flush()` not `commit()`. Commit is always called explicitly at the service/worker level.

---

## Redis Interactions

| Step | Key Pattern | Operation | TTL | Purpose |
|---|---|---|---|---|
| 4 | `rag:idem:{content_hash}` | GET | — | Layer 1 duplicate check |
| 7 | `rag:idem:{content_hash}` | SETEX | 7 days | Set idempotency after commit |
| 7 | `rag:queue:ingestion` | RPUSH | — | Enqueue job for worker |
| 8 | `rag:queue:ingestion` | BLPOP (timeout=5s) | — | Worker dequeue (blocking) |
| 9 | `rag:lease:{job_id}` | SET NX EX | 360s | Acquire distributed lease |
| 14 | `rag:emb:v1:{chunk_hash}` | GET | — | Embedding cache lookup |
| 16 | `rag:emb:v1:{chunk_hash}` | SETEX | 30 days | Cache embedding after API call |
| 20 | `rag:lease:{job_id}` | DEL | — | Release lease (finally block) |

**Defined but unused in ingestion**:
- `rag:job:{job_id}` — defined in `keys.py` but never written during ingestion
- `rag:query:{ver}:{hash}:{top_k}` — query result cache (retrieval path only)
- `rag:reindex:lock:{ver}` — re-indexing lock (not yet implemented)

---

## FAISS Lifecycle

### Startup
`get_faiss_manager(model_version="v1", dimension=1536)` is called the first time a worker processes a chunk.

If `faiss_load_on_startup=True` (default):
- If `faiss_indexes/v1/index.faiss` exists → `faiss.read_index()` → `_next_id = index.ntotal`
- If file is corrupt → `_rebuild_from_db()` is called → **creates empty index only** (does NOT reload vectors from PostgreSQL)
- If file does not exist → `_create_new_index()` → `IndexIDMap(IndexFlatL2(1536))`, `_next_id=0`

### Per-Chunk Write
1. `_write_lock` acquired (threading.Lock)
2. `ids = [_next_id, ..., _next_id + len(vectors) - 1]`
3. `index.add_with_ids(vectors, ids)`
4. `_next_id += len(vectors)`
5. `_persist()` → atomic rename from `.tmp`
6. `_write_lock` released

### Persistence
`faiss_indexes/v1/index.faiss.tmp` written first, then renamed to `faiss_indexes/v1/index.faiss`. Crash between write and rename leaves `.tmp` file on disk (harmless, ignored on next load).

### Architecture Gaps
- `_rebuild_from_db()` logs `faiss_index_rebuild_triggered` but calls `_create_new_index()` only — existing chunk embeddings in PostgreSQL are NOT reloaded. A full re-index requires manual intervention.
- `_next_id` is in-memory only. Thread-safe within a single process. Not safe across multiple processes.
- No vector deletion mechanism — FAISS `IndexFlatL2` does not support `remove_ids` without full rebuild.

---

## Failure Points

| # | Location | Failure Type | Behavior | Classification |
|---|---|---|---|---|
| F1 | Step 2 | Empty file upload | HTTP 400 immediately | Handled gracefully |
| F2 | Step 4 | Redis unavailable (idempotency GET) | Exception → HTTP 500 | Fatal to request |
| F3 | Step 6 | PG `content_hash` unique constraint race | `IntegrityError` → HTTP 500 | Unhandled race condition |
| F4 | Step 7 | Redis `RPUSH` fails after commit | Job orphaned in DB as PENDING forever | **Architectural gap** |
| F5 | Step 9 | Lease already held | Silent skip, no retry | By design (idempotency) |
| F6 | Step 10 | Job not found in DB | Log error, return — job never processed | Silent failure |
| F7 | Step 13 | Empty document content | `chunk_text("")` returns `[]` — zero chunks committed | Edge case: COMPLETED with 0 chunks |
| F8 | Step 15 | OpenAI `RateLimitError` (exhausted) | `TransientEmbeddingError` → job retried up to 3 times | Handled via `failure_classifier` |
| F9 | Step 15 | OpenAI auth / non-rate-limit error | Also wrapped as `TransientEmbeddingError` → retried | All API errors treated as transient |
| F10 | Step 15 | All 3 worker retries exhausted | `status=FAILED` persisted, error_message + error_type written | Terminal state |
| F11 | Step 18 | FAISS `add_vectors` exception | Warning logged, continues — chunk in PG without FAISS ID | **Silent data inconsistency** |
| F12 | Step 18 | FAISS `_rebuild_from_db` on corrupt index | Creates empty index — all prior vectors lost from FAISS | **Data loss risk** |
| F13 | Step 19 | `session.commit()` fails after FAISS writes | PG rollback, FAISS not rolled back — vectors orphaned in FAISS | **FAISS/PG divergence** |
| F14 | Step 9 | Lease TTL (360s) expires mid-job | Second worker can acquire lease and double-process | Race condition under slow processing |

### Retry Behavior (Worker)

- `classify_error(exc)` → `"transient"` or `"fatal"` (unknown defaults to `"transient"`)
- **Transient + retries remaining**: increment `retry_count`, set `status=PENDING`, re-enqueue, apply exponential backoff (`1s × 2^attempt + jitter`, capped at 60s)
- **Transient + retries exhausted** (`retry_count >= 3`): set `status=FAILED`
- **Fatal**: set `status=FAILED` immediately
- Error state written in a **new session** (`async_session_factory()`) because the original session was rolled back

---

## Observability and Logging

All log events use structured JSON via `structlog`. Every event auto-includes `correlation_id` (if set), `level`, `logger`, and ISO timestamp.

| Event Name | Level | Location | Key Fields |
|---|---|---|---|
| `duplicate_document_detected` | INFO | `ingestion/service.py` | `content_hash`, `existing_job_id` |
| `ingestion_job_created` | INFO | `ingestion/service.py` | `job_id`, `document_id`, `filename` |
| `worker_started` | INFO | `workers/ingestion_worker.py` | — |
| `job_lease_already_held` | WARNING | `workers/ingestion_worker.py` | `job_id` |
| `job_not_found` | ERROR | `workers/ingestion_worker.py` | `job_id` |
| `embedding_cache_hit` | DEBUG | `embeddings/service.py` | `model_version` |
| `embedding_cache_miss` | INFO | `embeddings/service.py` | `model_version` |
| `embedding_rate_limited` | WARNING | `embeddings/providers/openai.py` | `attempt`, `delay`, `error` |
| `embeddings_computed` | INFO | `embeddings/service.py` | `total`, `cached`, `api_calls`, `model_version` |
| `faiss_index_loaded` | INFO | `retrieval/faiss_manager.py` | `path`, `ntotal`, `model_version` |
| `faiss_index_created` | INFO | `retrieval/faiss_manager.py` | `dimension`, `model_version` |
| `faiss_index_corrupted` | ERROR | `retrieval/faiss_manager.py` | `path`, `error`, `model_version` |
| `faiss_index_rebuild_triggered` | WARNING | `retrieval/faiss_manager.py` | `model_version` |
| `faiss_add_failed` | WARNING | `workers/ingestion_worker.py` | `error`, `chunk_index` |
| `faiss_index_persisted` | DEBUG | `retrieval/faiss_manager.py` | `path` |
| `faiss_index_rebuilt` | INFO | `retrieval/faiss_manager.py` | `ntotal`, `model_version` |
| `job_timeout_checkpoint` | WARNING | `workers/ingestion_worker.py` | `job_id`, `chunk_index` |
| `job_failed` | ERROR | `workers/ingestion_worker.py` | `job_id`, `error`, `error_category`, `retry_count` + exc_info |
| `job_completed` | INFO | `workers/ingestion_worker.py` | `job_id`, `chunks` |

**Correlation ID Propagation**:
- Set in `CorrelationIDMiddleware` (Step 1) via `ContextVar`
- Persisted to `ingestion_jobs.correlation_id` (Step 6)
- Restored from DB in worker (Step 10) via `set_correlation_id(job.correlation_id)`
- Auto-injected into every log event by `_add_correlation_id` structlog processor

---

## Critical Dependencies

| Dependency | Used In | Failure Impact | Default Config |
|---|---|---|---|
| **Redis** | Steps 4, 7, 8, 9, 14, 16, 20 | API 500 on idempotency check; worker cannot dequeue | `localhost:6379` |
| **PostgreSQL** | Steps 5, 6, 10, 11, 13, 17, 18, 19, 20 | Full pipeline failure | `localhost:5432/rag_db` |
| **OpenAI API** | Step 15 | All cache-miss embeddings fail → job retried → FAILED | Requires `OPENAI_API_KEY` in `.env` |
| **FAISS on-disk** | Steps 8, 18 | Index recreated empty on corruption (data loss) | `faiss_indexes/v1/index.faiss` |
| **`OPENAI_API_KEY`** | Step 12+15 | Empty by default; `AsyncOpenAI` constructed but calls fail | Must be set in `.env` — current blocker |

---

## Architectural Risks

| # | Risk | Severity | Location | Description |
|---|---|---|---|---|
| R1 | **Orphaned PENDING jobs** | High | Step 7 | `RPUSH` fails after DB commit. Job row exists with `status=PENDING` but never enters the queue. No reconciliation loop to detect and re-enqueue stale PENDING jobs. |
| R2 | **`_rebuild_from_db()` is a stub** | High | Step 18 / FAISSManager | On corrupt index, only an empty index is created. All previously embedded chunk vectors are dropped from FAISS. Recovery requires manual full re-index. |
| R3 | **FAISS / PostgreSQL divergence on FAISS exception** | High | Step 18 | FAISS add failures are caught and logged with `WARNING` but do not abort the job. Chunks land in PostgreSQL without `faiss_index_id`, making them permanently non-retrievable without a re-indexing run. |
| R4 | **No document content size guard** | Medium | Step 7 | Full document content is serialized into the Redis queue payload (`RPUSH`). No maximum size check. Large documents can saturate Redis memory or hit `maxmemory` limits silently. |
| R5 | **`_next_id` in-memory only** | Medium | Step 18 / FAISSManager | Restart re-derives `_next_id` from `index.ntotal`. Correct only if the persisted index is in sync with PostgreSQL. Missed `_persist()` calls (e.g., `faiss_persist_after_writes=False`) can cause ID collisions after restart. |
| R6 | **Lease TTL shorter than worst-case job time** | Medium | Step 9 | Lease TTL = 360s, job timeout = 300s. Under load or slow OpenAI responses, a job might still be running when the lease expires — enabling a second worker to acquire the lease and double-process the same job. |
| R7 | **All OpenAI errors treated as transient** | Low | Step 15 | Non-retriable errors (authentication, invalid model, quota exceeded) are wrapped as `TransientEmbeddingError` and retried 3 times before failing. This wastes retry budget and delays the terminal FAILED state. |
| R8 | **Race on `content_hash` unique insert** | Low | Step 6 | Two concurrent uploads of the same document can both pass the idempotency checks (Steps 4–5) and attempt simultaneous `INSERT INTO documents`. Only one succeeds; the other gets an `IntegrityError` that propagates as HTTP 500 rather than a graceful duplicate response. |

---

## Questions / Ambiguities Found

| # | Question | Status | Location |
|---|---|---|---|
| Q1 | What monitors for `status=PENDING` jobs with no corresponding queue entry? | **Unimplemented** | No reconciliation worker exists |
| Q2 | `_rebuild_from_db()` — should this load embeddings from `chunks` table? | **Stub** — only creates empty index | `faiss_manager.py:58-63` |
| Q3 | On FAISS exception mid-loop, should the job abort or skip the chunk? | **Currently: skip** — architectural ambiguity | `ingestion_worker.py:84-96` |
| Q4 | Is `rag:job:{job_id}` (defined in `keys.py`) ever written? | **Not Verified** — key defined but no `SETEX rag:job:*` found in ingestion path | `cache/keys.py:8-9` |
| Q5 | What happens to `.tmp` FAISS file left by a crash during atomic rename? | **Benign** — ignored on next load, but orphaned file accumulates | `faiss_manager.py:88-93` |
| Q6 | `embed_texts()` (batch) vs `embed_text()` (per-chunk in worker) — why not batch all chunks? | **Per-chunk** is used in worker loop. Batch would reduce API calls but complicates timeout checkpointing. **Not Verified as intentional.** | `ingestion_worker.py:72` |
| Q7 | `total_chunks` flushed before chunks are created — if worker crashes after flush but before chunk loop, `total_chunks > 0` but `chunks` table is empty. | **Unhandled** | `ingestion_worker.py:61-64` |

---

## Top 5 Most Important Ingestion Components

1. **`IngestionWorker` (`app/workers/ingestion_worker.py`)** — Orchestrates all background processing: lease, status transitions, chunking, embedding, FAISS write, and retry logic. Every other component is a dependency of this one.

2. **`IngestionService` (`app/ingestion/service.py`)** — Two-layer idempotency gatekeeper. Prevents duplicate processing and is the single transaction boundary that atomically creates Document + Job records before handing off to the queue.

3. **`FAISSManager` (`app/retrieval/faiss_manager.py`)** — Singleton vector index that makes documents retrievable. Thread-safe write path, atomic persistence, but has the most critical architectural gaps (stub rebuild, no FAISS rollback).

4. **`EmbeddingService` (`app/embeddings/service.py`)** — Cache-aware abstraction over the OpenAI provider. The 30-day embedding cache is the primary cost and latency optimization for repeated chunks across documents.

5. **`CorrelationIDMiddleware` + `logging.py` (`app/api/middleware/correlation.py`, `app/core/logging.py`)** — Establishes the observability spine. Correlation ID flows from HTTP request through DB persistence to worker via ContextVar and structlog processor — without it, tracing cross-boundary failures would be impossible.

---

## Top 5 Architectural Risks (Summary)

1. **R1 — Orphaned PENDING jobs**: Queue write failure leaves jobs in limbo permanently. Add a reconciliation worker or a transactional outbox pattern.

2. **R2 — `_rebuild_from_db()` stub**: Corrupt FAISS index causes silent total vector loss. Implement actual reload from `chunks` table embeddings.

3. **R3 — FAISS/PG divergence**: FAISS exception during per-chunk write is silently swallowed. Chunks end up in PostgreSQL but unretrievable. Treat FAISS failures as fatal to the chunk loop.

4. **R4 — No content size guard on queue payload**: Large documents can crash Redis or starve other jobs. Add a size check before `RPUSH` and consider streaming or S3-backed payloads.

5. **R6 — Lease TTL race**: Lease can expire before slow jobs finish, enabling double-processing. Extend lease TTL or implement lease renewal during long chunk loops.
