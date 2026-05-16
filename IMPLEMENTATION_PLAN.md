# Production RAG System - Phased Implementation Plan

## Refinement Summary

| Refinement | Applied To | Change |
|------------|-----------|--------|
| Observability Baseline | Phase 1 | Moved structured logging + correlation IDs from Phase 7 |
| Async & Failure Semantics | Phase 5 | Added explicit timeout, retry, classification policies |
| FAISS Lifecycle | Phase 6 | Added load policy, crash recovery, re-index locking |
| Retrieval Guardrails | Phase 6 | Added top-K bounds, similarity threshold, empty result handling |
| Generation Determinism | Phase 7 | Added temperature, token limits, strict validation |
| **Python version** | Phase 1 | 3.12 recommended (compatibility) |
| **Embedding determinism** | Phase 4 | Via caching/persistence only |
| **Worker timeout** | Phase 5 | Cooperative checkpoint-based |
| **FAISS rebuild** | Phase 6 | Persist embeddings per chunk |
| **Generation seed** | Phase 7 | "if supported" + temperature=0 primary |

---

## Phase 1: Project Foundation and Observability Baseline

### Goal
Establish project skeleton, configuration, database infrastructure, **and foundational observability**. Correlation IDs and structured logging are implemented first so all subsequent phases inherit traceability.

### Implementation Steps

1. **Initialize uv Project**
   - Create `pyproject.toml` with Python 3.12
   - Core dependencies: fastapi, uvicorn, sqlalchemy[asyncio], asyncpg, alembic, redis, faiss-cpu, pydantic-settings, pytest, pytest-asyncio, **structlog**

   **Python Version Note:**
   - Python 3.12 recommended for broader dependency compatibility
   - Python 3.13 may be used if all dependencies confirm support
   - **Compatibility risk:** faiss-cpu, some async libraries may lag on 3.13 releases
   - Verify with `uv pip compile --python-version 3.12` before finalizing

2. **Create Directory Structure**
   - All directories per CLAUDE.md specification
   - Add `__init__.py` to all packages

3. **Implement Core Configuration**
   - `app/core/config.py` with Pydantic Settings
   - Environment-based config for PostgreSQL, Redis, FAISS paths
   - Embedding model version configuration
   - **[REFINED]** Logging configuration (level, format, output)

4. **Implement Core Exceptions**
   - `app/core/exceptions.py` with exception hierarchy
   - `RAGBaseException` as root
   - `TransientError` vs `FatalError` distinction
   - Subclasses: `IngestionError`, `RetrievalError`, `GenerationError`

5. **Implement Core Utilities**
   - `app/core/utils.py` for shared utilities
   - **[REFINED]** Correlation ID generator (UUID4-based)
   - Timestamp utilities (ISO 8601)
   - Hash functions for idempotency (SHA-256)

6. **[REFINED] Implement Structured Logging**
   - `app/core/logging.py`
   - Structured JSON logging via structlog
   - Correlation ID injection into all log entries
   - Log context manager for adding fields
   - Error categorization helper (transient/fatal)

7. **[REFINED] Implement Correlation ID Middleware**
   - `app/api/middleware/correlation.py`
   - Generate ID on request entry (or accept from header)
   - Store in contextvars for propagation
   - Include in all response headers
   - **Propagation chain:** API -> worker -> retrieval -> generation

8. **[REFINED] Implement Request Logging Middleware**
   - `app/api/middleware/logging.py`
   - Log request entry with correlation ID
   - Log response with status, duration
   - Log errors with categorization

9. **Setup Database Layer**
   - `app/db/session.py` with async engine and session factory
   - `app/db/base.py` with declarative base

10. **Initialize Alembic**
    - `alembic.ini` configuration
    - `alembic/env.py` for async migrations

11. **Create Application Entrypoint**
    - `main.py` with FastAPI app factory
    - Lifespan context manager
    - **[REFINED]** Middleware registration order: correlation -> logging
    - Health check endpoint `/health`

### Files to Create

| File | Purpose | Status |
|------|---------|--------|
| `/pyproject.toml` | Dependency manifest | |
| `/main.py` | Application entrypoint | |
| `/app/core/config.py` | Pydantic Settings | |
| `/app/core/exceptions.py` | Exception hierarchy | |
| `/app/core/utils.py` | Shared utilities | |
| `/app/core/logging.py` | Structured JSON logging | **[NEW]** |
| `/app/api/middleware/correlation.py` | Correlation ID middleware | **[NEW]** |
| `/app/api/middleware/logging.py` | Request logging middleware | **[NEW]** |
| `/app/db/session.py` | Async engine/session factory | |
| `/app/db/base.py` | SQLAlchemy declarative base | |
| `/alembic.ini` | Alembic configuration | |
| `/alembic/env.py` | Async migration environment | |
| `/tests/conftest.py` | Pytest fixtures | |
| `/tests/core/test_logging.py` | Logging tests | **[NEW]** |
| `/tests/core/test_correlation.py` | Correlation ID tests | **[NEW]** |

### Testing Requirements

1. **Configuration Tests**
   - Config loads from environment
   - Missing required values raise errors
   - Defaults applied correctly

2. **Health Check Test**
   - `/health` returns 200

3. **Exception Tests**
   - Hierarchy inheritance
   - Transient vs fatal categorization

4. **[REFINED] Logging Tests**
   - Logs are valid JSON
   - Correlation ID present in every log entry
   - Error categorization correct

5. **[REFINED] Correlation ID Tests**
   - ID generated on request entry
   - ID propagates via contextvars
   - ID included in response header

### Validation Gates

- [ ] `uv sync` completes
- [ ] Server starts with `uv run uvicorn main:app`
- [ ] `/health` returns `{"status": "ok"}`
- [ ] **[REFINED]** All logs are structured JSON
- [ ] **[REFINED]** Correlation ID present in request/response cycle
- [ ] `uv run pytest` passes

### What NOT to Implement Yet

- Database models (Phase 2)
- Redis client (Phase 3)
- Business logic
- API routes beyond health check

---

## Phase 2: Database Models and Migrations

*No refinements - original plan preserved.*

### Goal
Define SQLAlchemy models for documents, chunks, ingestion jobs. Create initial migration. Implement repository pattern.

### Implementation Steps

1. **Define Document Model**
   - Fields: `id`, `content_hash`, `filename`, `mime_type`, `total_chunks`, `created_at`, `updated_at`
   - Content hash (SHA-256) for idempotency

2. **Define Chunk Model**
   - Fields: `id`, `document_id` (FK), `chunk_index`, `content`, `content_hash`, `embedding_model_version`, `faiss_index_id`, **`embedding_vector`**, `created_at`
   - `embedding_model_version` for version filtering
   - **[ADDED] `embedding_vector`:** Persisted embedding for deterministic FAISS rebuild
     - Type: PostgreSQL `BYTEA` (serialized float32 array) or `ARRAY[REAL]`
     - Alternative: Use `pgvector` extension if available
     - Size: ~3KB per chunk (768 dimensions x 4 bytes)

3. **Define IngestionJob Model**
   - Fields: `id`, `document_id` (FK), `status`, `error_message`, `error_type`, `retry_count`, `correlation_id`, `created_at`, `updated_at`, `completed_at`
   - Status enum: `PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`

4. **Define EmbeddingModelVersion Model**
   - Fields: `id`, `model_name`, `version`, `dimension`, `is_active`, `created_at`

5. **Create Repositories**
   - Document, Chunk, IngestionJob, EmbeddingModel repositories
   - All async, no raw SQL

6. **Generate Initial Migration**

### Files to Create

| File | Purpose |
|------|---------|
| `/app/db/models/__init__.py` | Models package |
| `/app/db/models/document.py` | Document SQLAlchemy model |
| `/app/db/models/chunk.py` | Chunk SQLAlchemy model |
| `/app/db/models/ingestion_job.py` | IngestionJob SQLAlchemy model |
| `/app/db/models/embedding_model.py` | EmbeddingModelVersion model |
| `/app/db/repositories/__init__.py` | Repositories package |
| `/app/db/repositories/base.py` | Base repository class |
| `/app/db/repositories/document.py` | Document repository |
| `/app/db/repositories/chunk.py` | Chunk repository |
| `/app/db/repositories/ingestion_job.py` | IngestionJob repository |
| `/app/db/repositories/embedding_model.py` | EmbeddingModel repository |
| `/alembic/versions/001_initial_schema.py` | Initial migration |
| `/tests/db/__init__.py` | DB tests package |
| `/tests/db/test_models.py` | Model tests |
| `/tests/db/test_repositories.py` | Repository tests |

### Testing Requirements

1. **Model Tests**
   - Test model instantiation with required fields
   - Test relationships (Document -> Chunks)
   - Test field constraints (not null, unique)

2. **Repository Tests**
   - Test CRUD operations for each repository
   - Test document lookup by content hash
   - Test chunk retrieval by embedding version filter
   - Test ingestion job status updates

3. **Migration Tests**
   - Test migration applies cleanly to empty database
   - Test migration rollback works

### Validation Gates

- [ ] `alembic upgrade head` runs without errors
- [ ] All model relationships work (FK constraints enforced)
- [ ] Repository CRUD operations work async
- [ ] Content hash uniqueness enforced at DB level
- [ ] `uv run pytest tests/db/` all pass

### Risk Areas

| Risk | Mitigation |
|------|------------|
| Async session management in repositories | Use async context managers consistently |
| Migration generation missing fields | Review autogenerated migrations manually |
| Index performance for chunk queries | Add indexes on `document_id`, `embedding_model_version` |

### What NOT to Implement Yet

- Redis caching layer
- FAISS integration
- Actual chunking logic
- API routes

---

## Phase 3: Redis Cache Layer

*No refinements - original plan preserved.*

### Goal
Implement Redis client with connection pooling. Create caching abstractions with embedding version in keys.

### Implementation Steps

1. **Create Redis Client** - `app/cache/client.py`
   - Async Redis connection
   - Connection pool configuration
   - Health check method
   - Graceful connection handling

2. **Implement Cache Key Builder** - `app/cache/keys.py`
   - Namespace prefixes for different cache types
   - Embedding model version embedded in keys
   - Format: `rag:{type}:{version}:{identifier}`

3. **Implement Job State Cache** - `app/cache/job_state.py`
   - Store/retrieve ingestion job state
   - TTL-based expiration
   - Atomic state transitions

4. **Implement Idempotency Cache** - `app/cache/idempotency.py`
   - Content hash lookup before ingestion
   - Prevents duplicate processing
   - TTL long enough to span retry windows

5. **Implement Embedding Cache Interface** - `app/cache/embedding_cache.py`
   - Cache computed embeddings by content hash + model version
   - Reduces redundant embedding API calls
   - Interface only - populated in Phase 4

6. **Implement Query Result Cache Interface** - `app/cache/query_cache.py`
   - Cache retrieval results by query hash + model version
   - Interface only - populated in Phase 5

7. **Update App Lifespan**
   - Initialize Redis on startup
   - Close connections on shutdown
   - Health check includes Redis status

### Files to Create

| File | Purpose |
|------|---------|
| `/app/cache/client.py` | Async Redis client |
| `/app/cache/keys.py` | Cache key builder |
| `/app/cache/job_state.py` | Job state caching |
| `/app/cache/idempotency.py` | Idempotency key caching |
| `/app/cache/embedding_cache.py` | Embedding cache interface |
| `/app/cache/query_cache.py` | Query result cache interface |
| `/tests/cache/__init__.py` | Cache tests package |
| `/tests/cache/test_client.py` | Redis client tests |
| `/tests/cache/test_keys.py` | Key builder tests |
| `/tests/cache/test_job_state.py` | Job state tests |
| `/tests/cache/test_idempotency.py` | Idempotency tests |

### Testing Requirements

1. **Redis Client Tests**
   - Test connection establishment
   - Test connection pool behavior
   - Test reconnection on failure

2. **Cache Key Tests**
   - Test key format includes embedding version
   - Test key uniqueness for different inputs
   - Test key consistency (same input = same key)

3. **Job State Tests**
   - Test state storage and retrieval
   - Test TTL expiration
   - Test atomic state transitions

4. **Idempotency Tests**
   - Test idempotency key creation
   - Test duplicate detection
   - Test TTL behavior

### Validation Gates

- [ ] Redis connects successfully on app startup
- [ ] `/health` includes Redis status
- [ ] Cache keys include embedding model version
- [ ] Idempotency correctly prevents duplicate processing
- [ ] `uv run pytest tests/cache/` all pass

### Risk Areas

| Risk | Mitigation |
|------|------------|
| Redis connection failures | Implement retry logic, health checks |
| Cache key collisions | Use SHA-256 for content hashing |
| TTL misconfiguration | Make TTLs configurable via settings |
| Cache invalidation complexity | Start simple - invalidate on re-index only |

### What NOT to Implement Yet

- Actual embedding computation
- FAISS vector store
- Background workers
- API routes beyond health check

---

## Phase 4: Embedding Abstraction Layer

### Goal
Create model-agnostic embedding interface. Implement OpenAI provider. Ensure versioning and caching.

### Implementation Steps

1. **Define Embedding Interface** - `app/embeddings/interface.py`
   ```python
   class EmbeddingProvider(Protocol):
       model_name: str
       model_version: str
       dimension: int
       async def embed_texts(self, texts: list[str]) -> list[list[float]]: ...
       async def embed_query(self, query: str) -> list[float]: ...
   ```

2. **Implement OpenAI Provider** - `app/embeddings/providers/openai.py`
   - Uses OpenAI embeddings API
   - Batching support for efficiency
   - Rate limit handling
   - Returns consistent dimension vectors

3. **Implement Embedding Service** - `app/embeddings/service.py`
   - Wraps provider with caching
   - Checks embedding cache before API call
   - Stores results in cache after computation
   - **Persists embedding vector to Chunk record** (for deterministic rebuild)
   - Logs embedding model version

4. **Implement Provider Factory** - `app/embeddings/factory.py`
   - Create provider from configuration
   - Supports adding new providers without refactoring

5. **Register Embedding Model in Database**
   - On startup, ensure current model version exists
   - Mark as active if configured

6. **Update Configuration**
   - Add embedding provider settings
   - API keys via environment variables
   - Model name and version in config

### Files to Create

| File | Purpose |
|------|---------|
| `/app/embeddings/interface.py` | EmbeddingProvider protocol |
| `/app/embeddings/providers/__init__.py` | Providers package |
| `/app/embeddings/providers/openai.py` | OpenAI embedding provider |
| `/app/embeddings/service.py` | Embedding service with caching |
| `/app/embeddings/factory.py` | Provider factory |
| `/tests/embeddings/__init__.py` | Embeddings tests package |
| `/tests/embeddings/test_interface.py` | Interface tests |
| `/tests/embeddings/test_openai.py` | OpenAI provider tests |
| `/tests/embeddings/test_service.py` | Service tests with mocking |

### Testing Requirements

1. **Interface Tests**
   - Test protocol compliance
   - Test dimension consistency

2. **Provider Tests (with mocking)**
   - Test embedding generation
   - Test batching behavior
   - Test error handling (API failures)
   - Test rate limit handling

3. **Service Tests**
   - Test cache hit path (no API call)
   - Test cache miss path (API call + cache write)
   - Test version included in cache key

4. **Determinism Tests**
   - Same text produces same embedding **when served from cache**
   - Different texts produce different embeddings

   **Determinism Clarification:**
   - **Guaranteed:** Identical text returns identical embedding vector when retrieved from cache or database
   - **Not guaranteed:** Vendor embedding APIs (OpenAI, etc.) are NOT promised to be bit-identical across non-cached calls; model updates, floating-point variance, or backend changes may cause drift
   - **Mitigation:** Always cache embeddings on first computation; never recompute for same content+version unless explicitly re-indexing
   - **Implication:** Determinism is achieved via persistence, not API guarantees

### Validation Gates

- [ ] Embedding provider implements protocol correctly
- [ ] Cache prevents redundant API calls
- [ ] Embedding version logged on every operation
- [ ] Adding new provider requires no changes to retrieval
- [ ] `uv run pytest tests/embeddings/` all pass

### Risk Areas

| Risk | Mitigation |
|------|------------|
| API rate limits | Implement exponential backoff |
| Cost of embeddings | Cache aggressively, batch requests |
| Dimension mismatch between versions | Validate dimension matches config |
| Provider API changes | Abstract behind interface |
| Embedding drift on recomputation | Persist embeddings; avoid recomputation |

### What NOT to Implement Yet

- FAISS storage
- Ingestion pipeline
- Retrieval logic
- LLM generation

---

## Phase 5: Ingestion Pipeline

### Goal
Implement document upload, deterministic chunking, background job processing with **explicit failure semantics**.

### Implementation Steps

1. **Implement Chunking Logic**
   - `app/ingestion/chunker.py`
   - Deterministic algorithm (no randomness)
   - Configurable chunk size and overlap
   - Same document -> identical chunks always

2. **Implement Ingestion Service**
   - `app/ingestion/service.py`
   - Idempotency check (content hash)
   - Creates Document + IngestionJob records
   - **[REFINED]** Stores correlation ID in job record
   - Enqueues job, returns immediately

3. **[REFINED] Define Worker Configuration**
   ```python
   # app/workers/config.py
   class WorkerConfig:
       JOB_TIMEOUT_SECONDS: int = 300          # 5 minutes per job
       MAX_RETRY_ATTEMPTS: int = 3
       RETRY_BASE_DELAY_SECONDS: float = 1.0
       RETRY_MAX_DELAY_SECONDS: float = 60.0
       RETRY_EXPONENTIAL_BASE: float = 2.0
   ```

4. **[REFINED] Implement Failure Classification**
   ```python
   # app/workers/failure_classifier.py
   TRANSIENT_ERRORS = (
       ConnectionError,
       TimeoutError,
       redis.ConnectionError,
       httpx.TimeoutException,
       httpx.ConnectError,
   )

   FATAL_ERRORS = (
       ValueError,           # Invalid document format
       ValidationError,      # Schema validation failure
       PermissionError,      # File access denied
       KeyError,             # Missing required field
   )

   def classify_error(exc: Exception) -> Literal["transient", "fatal"]:
       """Classify exception as transient (retry) or fatal (stop)."""
   ```

5. **[REFINED] Implement Background Worker**
   - `app/workers/ingestion_worker.py`

   **Timeout Enforcement (Cooperative):**
   - Timeout is enforced **cooperatively**, not via hard-kill
   - Worker checks elapsed time at safe checkpoints (between chunks, after embedding batches)
   - If timeout exceeded: stop processing, mark job as **transient failure**, release Redis lease
   - Job will be retried (counts toward MAX_RETRY_ATTEMPTS)
   - **Note:** True hard-kill requires multiprocessing with process termination; not implemented in MVP to avoid complexity
   - **Implication:** Long-running single operations (e.g., one very large embedding batch) may exceed timeout; mitigate by limiting batch sizes

   **Other Behaviors:**
   - **Retry policy:** Exponential backoff with jitter
     - Delay = `min(base * (2 ^ attempt) + jitter, max_delay)`
   - **Transient errors:** Retry up to `MAX_RETRY_ATTEMPTS`
   - **Fatal errors:** Immediately mark failed, persist error details
   - **Job pickup:** Redis lease pattern with TTL
   - **No silent drops:** Every job ends in COMPLETED or FAILED
   - Restore correlation ID from job record for logging

6. **[REFINED] Implement Retry State Machine**
   ```
   PENDING -> PROCESSING -> COMPLETED
                |
          [transient error OR timeout]
                |
          retry_count < MAX?
           /        \
         YES         NO
          |           |
       PENDING     FAILED
       (backoff)
                |
          [fatal error]
                |
             FAILED
   ```

7. **Implement Job Queue**
   - `app/workers/queue.py`
   - Redis-based with lease (prevents duplicate pickup)
   - Lease TTL = `JOB_TIMEOUT_SECONDS + buffer`

8. **Create API Endpoints**
   - `POST /ingest` - Returns job ID immediately
   - `GET /jobs/{job_id}` - Returns status, retry_count, error details

### Files to Create

| File | Purpose | Status |
|------|---------|--------|
| `/app/ingestion/chunker.py` | Deterministic chunking | |
| `/app/ingestion/service.py` | Ingestion orchestration | |
| `/app/workers/config.py` | Worker configuration | **[NEW]** |
| `/app/workers/failure_classifier.py` | Error classification | **[NEW]** |
| `/app/workers/ingestion_worker.py` | Background processor | |
| `/app/workers/queue.py` | Redis job queue | |
| `/app/api/routes/ingest.py` | Ingestion endpoints | |
| `/app/api/routes/jobs.py` | Job status endpoints | |
| `/app/api/schemas/ingest.py` | Ingestion request/response | |
| `/app/api/schemas/jobs.py` | Job status response | |
| `/tests/ingestion/__init__.py` | Ingestion tests package | |
| `/tests/ingestion/test_chunker.py` | Chunking tests | |
| `/tests/ingestion/test_service.py` | Service tests | |
| `/tests/workers/__init__.py` | Worker tests package | |
| `/tests/workers/test_ingestion_worker.py` | Worker tests | |
| `/tests/api/__init__.py` | API tests package | |
| `/tests/api/test_ingest.py` | Ingest endpoint tests | |

### Testing Requirements

1. **Chunking Tests (Critical)**
   - Same document -> identical chunks (100+ iterations)
   - Chunk order deterministic
   - Edge cases: empty doc, single char, exact chunk size

2. **Idempotency Tests**
   - Duplicate upload detected and skipped
   - No duplicate chunks created

3. **[REFINED] Worker Failure Tests**
   - Transient error triggers retry with backoff
   - Retry count increments correctly
   - Max retries exhausted -> FAILED status
   - Fatal error -> immediate FAILED, no retry
   - Cooperative timeout -> treated as transient error
   - Error details persisted in database

4. **[REFINED] No Silent Drop Tests**
   - Every enqueued job reaches terminal state
   - Worker crash -> job re-picked after lease expires
   - Correlation ID preserved across retries

### Validation Gates

- [ ] Chunking 100% deterministic (fuzz tested)
- [ ] Idempotency prevents duplicate processing
- [ ] **[REFINED]** Transient errors retry with exponential backoff
- [ ] **[REFINED]** Fatal errors fail immediately with details
- [ ] **[REFINED]** Cooperative timeout enforced at checkpoints
- [ ] **[REFINED]** No jobs dropped (all reach terminal state)
- [ ] **[REFINED]** Correlation ID propagates from API -> worker
- [ ] `uv run pytest tests/ingestion/ tests/workers/` passes

### Risk Areas

| Risk | Mitigation |
|------|------------|
| **[REFINED]** Cooperative timeout missed | Add checkpoints after every chunk/batch |
| **[REFINED]** Retry storms | Exponential backoff + jitter |
| **[REFINED]** Misclassified errors | Start conservative (more transient), tune |
| Worker crash during processing | Redis lease expires, job re-picked |

### What NOT to Implement Yet

- FAISS storage (chunks stored but not indexed)
- Retrieval endpoint
- LLM generation
- File type parsing (plain text only for now)

---

## Phase 6: FAISS Integration and Retrieval

### Goal
Integrate FAISS with **explicit lifecycle management** and **retrieval guardrails**.

### Implementation Steps

1. **[REFINED] Define FAISS Configuration**
   ```python
   # app/retrieval/config.py
   class FAISSConfig:
       INDEX_PATH: Path                    # Base path for index files
       LOAD_ON_STARTUP: bool = True        # vs lazy load on first query
       PERSIST_AFTER_WRITES: bool = True   # Immediate persistence
       INDEX_TYPE: str = "Flat"            # Deterministic (no approximation)

   class RetrievalConfig:
       TOP_K_DEFAULT: int = 5
       TOP_K_MAX: int = 50                 # Upper bound
       SIMILARITY_THRESHOLD: float = 0.0   # Minimum score (0.0 = no filter)
       EMPTY_RESULT_BEHAVIOR: str = "return_empty"  # or "raise_error"
   ```

2. **[REFINED] Implement FAISS Manager with Lifecycle**
   - `app/retrieval/faiss_manager.py`

   **Load Policy:**
   - If `LOAD_ON_STARTUP=True`: Load index during app lifespan startup
   - If `LOAD_ON_STARTUP=False`: Load on first query (lazy)
   - Index file path: `{INDEX_PATH}/{embedding_model_version}/index.faiss`

   **Crash Recovery:**
   - On startup, check index file exists and is valid
   - If corrupted: Log error, rebuild from database chunks
   - Rebuild triggered automatically, not silently ignored

   **Write Operations:**
   - After adding vectors: Persist immediately if `PERSIST_AFTER_WRITES=True`
   - Use atomic write (write to temp, rename)

   **Single-node Assumption:**
   - Only one FAISS index in memory per process
   - No distributed FAISS coordination
   - Horizontal scaling explicitly excluded (MVP)

3. **[REFINED] Implement Re-index with Locking**
   - `app/retrieval/reindex.py`

   **Embedding Persistence Decision: STORE PER CHUNK (Recommended)**

   - **Decision:** Embeddings are persisted in the Chunk record (`embedding_vector` field)
   - **Rationale:** Enables deterministic rebuild without recomputation; avoids cost and drift
   - **Tradeoff analysis:**
     | Approach | Determinism | Cost | Drift Risk |
     |----------|-------------|------|------------|
     | **Persist embeddings** | Guaranteed identical rebuild | Storage cost (~3KB per chunk for 768-dim float32) | None |
     | Recompute on rebuild | Not guaranteed | API cost on every rebuild | High (vendor model updates) |
   - **Chosen:** Persist embeddings for deterministic, cost-free rebuilds

   **Locking Strategy (single-node):**
   ```python
   REINDEX_LOCK_KEY = "rag:reindex:lock:{version}"
   REINDEX_LOCK_TTL = 3600  # 1 hour max

   async def acquire_reindex_lock(version: str) -> bool:
       """Returns True if lock acquired, False if already locked."""

   async def release_reindex_lock(version: str) -> None:
       """Release lock after reindex completes."""
   ```

   **Re-index Flow (Using Persisted Embeddings):**
   1. Acquire lock (fail if already running)
   2. Create new index in memory
   3. Load all chunks for version from DB **including persisted embedding vectors**
   4. Add vectors to new index (no recomputation)
   5. Atomic swap: write new index, rename old
   6. Clear query cache for version
   7. Release lock

4. **[REFINED] Implement Retrieval Service with Guardrails**
   - `app/retrieval/service.py`

   **Top-K Handling:**
   ```python
   def _validate_top_k(requested: int) -> int:
       if requested < 1:
           raise ValueError("top_k must be >= 1")
       if requested > RetrievalConfig.TOP_K_MAX:
           return RetrievalConfig.TOP_K_MAX  # Clamp, don't error
       return requested
   ```

   **Similarity Threshold:**
   ```python
   def _apply_threshold(results: list[SearchResult]) -> list[SearchResult]:
       threshold = RetrievalConfig.SIMILARITY_THRESHOLD
       return [r for r in results if r.score >= threshold]
   ```

   **Deterministic Sorting:**
   ```python
   def _stable_sort(results: list[SearchResult]) -> list[SearchResult]:
       # Primary: score DESC, Secondary: chunk_id ASC
       return sorted(results, key=lambda r: (-r.score, r.chunk_id))
   ```

   **Empty Result Handling:**
   ```python
   if not filtered_results:
       if RetrievalConfig.EMPTY_RESULT_BEHAVIOR == "raise_error":
           raise NoRelevantChunksError(query=query, threshold=threshold)
       else:
           return RetrievalResult(chunks=[], query=query)
   ```

5. **Update Ingestion Worker**
   - After embedding, add to FAISS
   - Store FAISS index ID in Chunk record
   - **Store embedding vector in Chunk record** (for rebuild)
   - Persist index after batch

6. **Implement Query Cache**
   - Cache key: `rag:query:{version}:{query_hash}:{top_k}`
   - TTL-based expiration
   - Invalidate on re-index

7. **Create Query API Endpoint**
   - `POST /query`
   - Parameters: `query`, `top_k` (optional, default 5, max 50)
   - Returns: ranked chunks with scores

### Files to Create

| File | Purpose | Status |
|------|---------|--------|
| `/app/retrieval/config.py` | FAISS + retrieval configuration | **[NEW]** |
| `/app/retrieval/faiss_manager.py` | FAISS index management | |
| `/app/retrieval/service.py` | Retrieval orchestration | |
| `/app/retrieval/reindex.py` | Re-indexing with locking | |
| `/app/api/routes/query.py` | Query endpoint | |
| `/app/api/schemas/query.py` | Query request/response | |
| `/tests/retrieval/__init__.py` | Retrieval tests package | |
| `/tests/retrieval/test_faiss_manager.py` | FAISS tests | |
| `/tests/retrieval/test_service.py` | Retrieval service tests | |
| `/tests/api/test_query.py` | Query endpoint tests | |

### Testing Requirements

1. **FAISS Lifecycle Tests**
   - **[REFINED]** Index loads on startup (if configured)
   - **[REFINED]** Index persists after writes
   - **[REFINED]** Crash recovery rebuilds corrupted index
   - **[REFINED]** Atomic write prevents partial corruption

2. **[REFINED] Re-index Locking Tests**
   - Concurrent re-index attempts blocked
   - Lock released after completion
   - Lock released on error (cleanup)

3. **[REFINED] Rebuild Determinism Tests**
   - Rebuild from persisted embeddings produces identical index
   - No API calls during rebuild (embeddings from DB)

4. **Retrieval Determinism Tests (Critical)**
   - Identical queries -> identical chunk IDs
   - **[REFINED]** Stable sorting verified: score DESC, chunk_id ASC
   - Version filtering correct

5. **[REFINED] Guardrail Tests**
   - top_k=0 raises error
   - top_k > MAX clamped to MAX
   - Similarity threshold filters correctly
   - Empty results handled per config

6. **Cache Tests**
   - Query results cached
   - Cache key includes version
   - Re-index clears cache

### Validation Gates

- [ ] FAISS index persists across restarts
- [ ] **[REFINED]** Index loads on startup (or first query per config)
- [ ] **[REFINED]** Corrupted index triggers rebuild
- [ ] **[REFINED]** Re-index uses persisted embeddings (no recomputation)
- [ ] **[REFINED]** Re-index acquires lock, prevents concurrent runs
- [ ] Identical queries return identical results (100x tested)
- [ ] **[REFINED]** Sorting is score DESC, chunk_id ASC
- [ ] **[REFINED]** top_k clamped to MAX, not errored
- [ ] **[REFINED]** Empty results handled gracefully
- [ ] `uv run pytest tests/retrieval/` passes

### Risk Areas

| Risk | Mitigation |
|------|------------|
| **[REFINED]** Index corruption | Atomic writes, rebuild on detect |
| **[REFINED]** Re-index race condition | Redis lock with TTL |
| **[REFINED]** Lock stuck after crash | TTL auto-expires lock |
| Memory limits with large index | Monitor, explicit rebuild strategy |

### What NOT to Implement Yet

- LLM generation
- Hybrid search (excluded from MVP)

---

## Phase 7: LLM Generation and Structured Output

### Goal
Implement LLM generation with **deterministic controls** and **strict schema validation**.

### Implementation Steps

1. **[REFINED] Define Generation Configuration**
   ```python
   # app/generation/config.py
   class GenerationConfig:
       # Determinism controls
       TEMPERATURE: float = 0.0            # Primary determinism control
       TOP_P: float = 1.0                   # No nucleus sampling
       SEED: int | None = 42               # Optional; provider-dependent

       # Token limits
       MAX_INPUT_TOKENS: int = 4000        # Context window budget
       MAX_OUTPUT_TOKENS: int = 1000       # Response limit

       # Validation
       STRICT_SCHEMA_VALIDATION: bool = True
       REJECT_MALFORMED_OUTPUT: bool = True
       MAX_GENERATION_RETRIES: int = 2     # Retry on malformed output
   ```

   **Determinism Strategy:**
   - **Primary:** `temperature=0.0` - eliminates sampling randomness
   - **Secondary:** `seed` parameter - use **if supported by provider** (OpenAI supports, others may not)
   - **Tertiary:** Strict schema validation + citation validation ensures output consistency
   - **Not relied upon:** Vendor guarantees of bit-identical output (may vary due to backend changes)
   - **Practical determinism:** Same query + same chunks + temperature=0 -> functionally identical answers (wording may vary slightly; structure/citations will match)

2. **Define Generation Interface**
   - `app/generation/interface.py`
   - Protocol for LLM providers

3. **[REFINED] Define Strict Output Schema**
   ```python
   # app/generation/schemas.py
   class Citation(BaseModel):
       chunk_id: str           # Must match retrieved chunk
       text_snippet: str       # Excerpt from chunk
       relevance_score: float  # 0.0 - 1.0

   class GenerationResponse(BaseModel):
       answer: str
       citations: list[Citation]
       confidence: float       # 0.0 - 1.0
       insufficient_context: bool

       @model_validator(mode='after')
       def validate_citations(self) -> 'GenerationResponse':
           """Ensure all citations reference valid chunks."""
           # Validation happens in service layer with chunk context
           return self
   ```

4. **[REFINED] Implement Citation Validator**
   ```python
   # app/generation/validators.py
   def validate_citations_match_chunks(
       response: GenerationResponse,
       retrieved_chunk_ids: set[str]
   ) -> None:
       """
       Raises ValidationError if any citation references
       a chunk_id not in the retrieved set.
       """
       for citation in response.citations:
           if citation.chunk_id not in retrieved_chunk_ids:
               raise HallucinatedCitationError(
                   cited_id=citation.chunk_id,
                   valid_ids=retrieved_chunk_ids
               )
   ```

5. **Implement OpenAI Generation Provider**
   - `app/generation/providers/openai.py`
   - **[REFINED]** Set `temperature=0.0`
   - **[REFINED]** Set `seed=42` **if supported by provider**
   - **[REFINED]** Use JSON mode or function calling for structured output
   - **[REFINED]** Validate response against schema before returning

6. **[REFINED] Implement Generation Service with Validation**
   - `app/generation/service.py`

   ```python
   async def generate(
       self,
       query: str,
       chunks: list[Chunk]
   ) -> GenerationResponse:
       retrieved_ids = {c.id for c in chunks}

       for attempt in range(GenerationConfig.MAX_GENERATION_RETRIES + 1):
           try:
               # Build prompt
               prompt = self.prompt_builder.build(query, chunks)

               # Call LLM
               raw_response = await self.provider.generate(prompt)

               # Parse and validate schema
               response = GenerationResponse.model_validate_json(raw_response)

               # Validate citations match retrieved chunks
               validate_citations_match_chunks(response, retrieved_ids)

               return response

           except (ValidationError, HallucinatedCitationError) as e:
               if attempt == GenerationConfig.MAX_GENERATION_RETRIES:
                   if GenerationConfig.REJECT_MALFORMED_OUTPUT:
                       raise MalformedLLMOutputError(
                           raw_output=raw_response,
                           validation_error=str(e)
                       )
                   # Fallback: return insufficient context
                   return GenerationResponse(
                       answer="Unable to generate valid response",
                       citations=[],
                       confidence=0.0,
                       insufficient_context=True
                   )
               # Retry with same prompt
               continue
   ```

7. **Implement Prompt Builder**
   - `app/generation/prompts.py`
   - System prompt with citation instructions
   - Context formatting with chunk IDs clearly labeled
   - Instruction to only cite provided chunk IDs

8. **Create Generate API Endpoint**
   - `POST /generate`
   - Calls retrieval service
   - Calls generation service
   - Returns validated structured response

### Files to Create

| File | Purpose | Status |
|------|---------|--------|
| `/app/generation/config.py` | Generation configuration | **[NEW]** |
| `/app/generation/interface.py` | LLM provider protocol | |
| `/app/generation/schemas.py` | Output schemas | |
| `/app/generation/validators.py` | Citation validator | **[NEW]** |
| `/app/generation/providers/__init__.py` | Providers package | |
| `/app/generation/providers/openai.py` | OpenAI generation | |
| `/app/generation/service.py` | Generation orchestration | |
| `/app/generation/prompts.py` | Prompt templates | |
| `/app/api/routes/generate.py` | Generate endpoint | |
| `/app/api/schemas/generate.py` | Generate request/response | |
| `/tests/generation/__init__.py` | Generation tests package | |
| `/tests/generation/test_service.py` | Generation service tests | |
| `/tests/generation/test_prompts.py` | Prompt tests | |
| `/tests/generation/test_validators.py` | Validator tests | |
| `/tests/api/test_generate.py` | Generate endpoint tests | |

### Testing Requirements

1. **[REFINED] Schema Validation Tests**
   - Valid response passes
   - Missing fields rejected
   - Invalid confidence range rejected
   - Malformed JSON rejected

2. **[REFINED] Citation Validation Tests**
   - All citations match retrieved chunks -> pass
   - One hallucinated citation -> rejected
   - Empty citations -> allowed
   - Citation to non-existent chunk_id -> rejected

3. **[REFINED] Determinism Tests**
   - Same query + chunks -> functionally equivalent response (with temperature=0)
   - Structure and citations match; wording may vary slightly

4. **[REFINED] Malformed Output Handling Tests**
   - Retry on validation failure
   - Max retries exhausted -> error or fallback per config
   - Fallback returns insufficient_context=True

5. **Insufficient Context Tests**
   - No relevant chunks -> insufficient_context=True
   - Low confidence -> explicit in response

### Validation Gates

- [ ] **[REFINED]** Temperature defaults to 0.0
- [ ] **[REFINED]** Seed used if provider supports it
- [ ] **[REFINED]** All citations validated against retrieved chunk IDs
- [ ] **[REFINED]** Hallucinated citations rejected (not returned)
- [ ] **[REFINED]** Malformed LLM output retried, then rejected
- [ ] **[REFINED]** Token limits enforced
- [ ] "Insufficient context" returned when no relevant chunks
- [ ] Correlation ID present in all logs
- [ ] `uv run pytest tests/generation/` passes

### Risk Areas

| Risk | Mitigation |
|------|------------|
| **[REFINED]** LLM output varies despite temperature=0 | Accept functional equivalence; validate structure/citations |
| **[REFINED]** Seed not supported by provider | Document as optional; don't rely on it |
| **[REFINED]** LLM hallucinates chunk IDs | Strict validation, clear prompt |
| **[REFINED]** Infinite retry loop | Max retry limit |
| Prompt injection | Input sanitization, output validation |

### What NOT to Implement

- Authentication (MVP excluded)
- Multi-tenancy (MVP excluded)
- Evaluation dashboards (MVP excluded)
- Cost tracking (MVP excluded)

---

## Cross-Cutting Concerns Checklist

### [REFINED] Observability (Now Phase 1)
- [ ] Structured JSON logging implemented in Phase 1
- [ ] Correlation ID middleware implemented in Phase 1
- [ ] ID propagates: API -> worker -> retrieval -> generation
- [ ] Embedding model version logged on every operation
- [ ] Error categorization (transient/fatal) in logs

### Determinism Verification Points
- [ ] Chunking produces identical results (Phase 5)
- [ ] **[REFINED]** Embedding determinism via caching/persistence only (Phase 4)
- [ ] **[REFINED]** Retrieval sorting: score DESC, chunk_id ASC (Phase 6)
- [ ] **[REFINED]** FAISS rebuild uses persisted embeddings (Phase 6)
- [ ] **[REFINED]** Generation with temperature=0.0; seed if supported (Phase 7)
- [ ] Cache keys are deterministic (Phase 3, 4, 6)

### [REFINED] Failure Semantics
- [ ] Worker timeout: 300s default, cooperative checkpoint-based (Phase 5)
- [ ] Max retries: 3 with exponential backoff (Phase 5)
- [ ] Transient vs fatal classification defined (Phase 5)
- [ ] No silent job drops (Phase 5)
- [ ] Fatal errors persisted with details (Phase 5)

### [REFINED] FAISS Lifecycle
- [ ] Load policy defined (startup vs lazy) (Phase 6)
- [ ] Crash recovery rebuilds index (Phase 6)
- [ ] Rebuild uses persisted embeddings (no recomputation) (Phase 6)
- [ ] Re-index locking prevents races (Phase 6)
- [ ] Single-node assumption explicit (Phase 6)

### [REFINED] Retrieval Guardrails
- [ ] Top-K max: 50 (Phase 6)
- [ ] Similarity threshold configurable (Phase 6)
- [ ] Stable sorting enforced (Phase 6)
- [ ] Empty result behavior defined (Phase 6)

### [REFINED] Generation Determinism
- [ ] Temperature: 0.0 (primary control) (Phase 7)
- [ ] Seed: if supported by provider (Phase 7)
- [ ] Token limits enforced (Phase 7)
- [ ] Schema validation strict (Phase 7)
- [ ] Citations validated against retrieved chunks (Phase 7)

---

## MVP Exclusions (Unchanged)

**NOT to be implemented:**
- Authentication / Authorization
- Multi-tenancy
- Hybrid search
- Agent frameworks
- UI / Frontend
- Fine-tuning
- Evaluation dashboards
- Cost tracking
- Horizontal scaling
- Distributed FAISS

---

## Summary of All Refinements Applied

| Area | Original | Refined |
|------|----------|---------|
| **Python version** | 3.13 | 3.12 (compatibility) |
| **Observability** | Phase 7 | Phase 1 (foundational) |
| **Embedding determinism** | Implicit | Via caching/persistence only; vendor APIs not guaranteed |
| **Worker timeout** | "killed" | Cooperative checkpoint-based |
| **Retry policy** | "retry with backoff" | Exponential: base=1s, max=60s, attempts=3 |
| **Failure classification** | Mentioned | Explicit classifier with error lists |
| **FAISS load** | Implicit startup | Configurable: startup vs lazy |
| **FAISS crash recovery** | Not specified | Detect + auto-rebuild |
| **FAISS rebuild** | Recompute embeddings | Persist embeddings per chunk (no recomputation) |
| **Re-index locking** | Not specified | Redis lock with TTL |
| **Top-K** | Configurable | Default=5, Max=50, clamped |
| **Similarity threshold** | Not specified | Configurable, default=0.0 |
| **Empty results** | Not specified | Configurable: return empty or raise |
| **Stable sorting** | Mentioned | Explicit: score DESC, chunk_id ASC |
| **Temperature** | Not specified | 0.0 (primary determinism control) |
| **Generation seed** | Fixed seed | "if supported" + temperature=0 primary |
| **Token limits** | Not specified | Input=4000, Output=1000 |
| **Citation validation** | Mentioned | Strict validator with rejection |
| **Malformed output** | Not specified | Retry up to 2x, then reject/fallback |

---

## Critical Files for Implementation

1. **/app/core/config.py** - Central configuration; foundation for all modules
2. **/app/core/logging.py** - Structured logging; enables observability from Phase 1
3. **/app/db/models/chunk.py** - Chunk model with `embedding_vector` field; critical for deterministic rebuild
4. **/app/embeddings/interface.py** - EmbeddingProvider protocol; abstraction layer
5. **/app/ingestion/chunker.py** - Deterministic chunking; any non-determinism breaks guarantees
6. **/app/workers/failure_classifier.py** - Error classification; retry vs fail decisions
7. **/app/retrieval/faiss_manager.py** - FAISS lifecycle; load, persist, recover
8. **/app/retrieval/service.py** - Retrieval with guardrails; stable sorting
9. **/app/generation/validators.py** - Citation validation; no hallucinations
10. **/app/generation/service.py** - Generation with determinism controls
