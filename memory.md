# Project Memory

**Last Updated**: 2026-06-13

**Note**: This file was created retroactively by analyzing the existing codebase. Dates marked [RETROACTIVE] are inferred from git history or estimated.

---

## Architecture Decisions

### AD-001: Async-First Architecture

**Date**: [RETROACTIVE - Estimated: Project Start]

**Decision**: FastAPI + SQLAlchemy 2.x async + asyncpg for all I/O operations

**Rationale**: Non-blocking I/O essential for background workers and API concurrency; modern Python async ecosystem mature enough for production; enables handling many concurrent ingestion jobs without thread pool exhaustion

**Alternatives Rejected**: Sync Flask/Django (blocking I/O limits concurrency), Celery with sync workers (external broker adds complexity)

**Evidence**: `app/db/session.py` uses `create_async_engine` and `async_sessionmaker`; all repository methods are `async def`; `main.py` uses FastAPI's native async support

**When to Revisit**:

- [ ] Async debugging overhead becomes prohibitive
- [ ] Critical sync-only library required with no async alternative
- [ ] Team unfamiliar with async patterns causing bugs

---

### AD-002: Three-Database Separation (PostgreSQL / FAISS / Redis)

**Date**: [RETROACTIVE - Estimated: Project Start]

**Decision**: PostgreSQL for document/chunk metadata only, FAISS for vector similarity search only, Redis for coordination and caching only

**Rationale**: Clear separation of concerns; FAISS optimized for dense vector similarity (in-memory, fast); Redis excels at ephemeral state and pub/sub; PostgreSQL provides ACID guarantees on metadata with proper indexing

**Alternatives Rejected**: pgvector (less mature at scale, mixed concerns), Pinecone/Weaviate (external dependency, cost), all-in-one solutions (vendor lock-in)

**Evidence**: `app/db/` contains only metadata models; `app/retrieval/faiss_manager.py` handles all vector operations; `app/cache/` handles all Redis operations; no vector storage in PostgreSQL

**When to Revisit**:

- [ ] pgvector matures and offers competitive performance
- [ ] Horizontal scaling required (FAISS is single-node)
- [ ] Managed vector DB becomes cost-effective for workload

---

### AD-003: Embedding Model Versioning

**Date**: [RETROACTIVE - Estimated: Project Start]

**Decision**: Each chunk stores `embedding_model_version`; retrieval filtered by version; cache keys include version; FAISS managers are singletons per version

**Rationale**: Model upgrades must not break existing retrieval; allows gradual re-indexing without downtime; enables A/B testing of embedding models; cache isolation prevents cross-model contamination

**Alternatives Rejected**: Global model version (requires full re-index on upgrade), no versioning (silent retrieval quality degradation)

**Evidence**: `app/db/models/chunk.py` has indexed `embedding_model_version` field; `app/cache/keys.py` includes version in all keys; `app/retrieval/faiss_manager.py` uses `_managers: dict[str, FAISSManager]` keyed by version

**When to Revisit**:

- [ ] Single-model constraint acceptable for MVP simplicity
- [ ] Version proliferation causes storage bloat
- [ ] Automated model evaluation pipeline available

---

### AD-004: Deterministic Chunking

**Date**: [RETROACTIVE - Estimated: Project Start]

**Decision**: Fixed 1000 character chunks with 200 character overlap; SHA256 content hash per chunk; frozen dataclass for immutability

**Rationale**: Identical input always produces identical chunks (enables idempotency); character-based chunking is language-agnostic; overlap preserves context at chunk boundaries; hash enables duplicate detection

**Alternatives Rejected**: Semantic chunking (non-deterministic, model-dependent), sentence-based (variable sizes complicate batching), no overlap (context loss at boundaries)

**Evidence**: `app/ingestion/chunker.py` defines `CHUNK_SIZE = 1000`, `CHUNK_OVERLAP = 200`; `TextChunk` is `@dataclass(frozen=True)`; uses deterministic sliding window algorithm

**When to Revisit**:

- [ ] Semantic chunking models become deterministic
- [ ] Retrieval quality degrades due to arbitrary chunk boundaries
- [ ] Multilingual content requires different chunking strategies

---

### AD-005: Two-Layer Idempotency

**Date**: [RETROACTIVE - Estimated: Project Start]

**Decision**: Redis cache (7-day TTL) checked first, PostgreSQL `content_hash` unique index as fallback

**Rationale**: Fast path via Redis (sub-millisecond); persistence survives Redis restarts; prevents duplicate processing and wasted compute; deterministic content hash enables reliable deduplication

**Alternatives Rejected**: DB-only (slower for hot path), Redis-only (lost on restart/eviction), no idempotency (duplicate ingestion wastes resources)

**Evidence**: `app/cache/idempotency.py` implements Redis check with `IDEMPOTENCY_TTL_SECONDS = 604800`; `app/ingestion/service.py` falls back to `DocumentRepository.get_by_content_hash()`; `Document.content_hash` has unique index

**When to Revisit**:

- [ ] Redis unavailability causes false re-ingestion
- [ ] 7-day TTL too short for use case
- [ ] Need content-aware deduplication (not just hash)

---

### AD-006: Transient vs Fatal Error Classification

**Date**: [RETROACTIVE - Estimated: Project Start]

**Decision**: Exception hierarchy with `TransientError` (retry) and `FatalError` (fail fast); worker classifies exceptions and only retries transient errors with exponential backoff

**Rationale**: Network/timeout errors should retry (often resolve); validation/logic errors should not (will always fail); explicit classification prevents silent failures and infinite retry loops

**Alternatives Rejected**: Retry all errors (wastes resources on permanent failures), retry none (fragile to transient issues), implicit classification (error-prone guessing)

**Evidence**: `app/core/exceptions.py` defines hierarchy: `RAGBaseException` → `TransientError`/`FatalError`; `app/workers/failure_classifier.py` classifies by exception type; `app/workers/config.py` sets `MAX_RETRY_ATTEMPTS = 3`

**When to Revisit**:

- [ ] Production data reveals misclassified errors
- [ ] Need circuit breaker pattern for cascading failures
- [ ] Error rates require dynamic retry policies

---

### AD-007: Structured LLM Output with Citation Validation

**Date**: [RETROACTIVE - Estimated: Project Start]

**Decision**: Pydantic schema (`GenerationResponse`) with `answer`, `citations[]`, `confidence`, `insufficient_context`; citations validated against retrieved chunk IDs before returning

**Rationale**: No hallucinated citations (validated against source); explicit uncertainty via confidence score; schema validation ensures consistent API responses; `insufficient_context` flag enables graceful degradation

**Alternatives Rejected**: Unstructured text (no citations, no confidence), trust LLM output (hallucination risk), post-hoc citation extraction (unreliable)

**Evidence**: `app/generation/schemas.py` defines Pydantic models; `app/generation/validators.py` implements `validate_citations_match_chunks()`; `app/generation/service.py` retries up to `max_generation_retries` on validation failure

**When to Revisit**:

- [ ] LLM tool use improves structured output reliability
- [ ] Citation granularity needs to change (sentence vs chunk)
- [ ] Confidence calibration requires fine-tuning

---

### AD-008: Redis-Backed Job Queue with Lease Locks

**Date**: [RETROACTIVE - Estimated: Project Start]

**Decision**: Redis list for job queue (RPUSH/BLPOP); distributed lease via SET NX with TTL; cooperative timeout checkpoints during processing

**Rationale**: Simple queue semantics (no external broker); lease prevents duplicate processing across worker instances; no Celery/RabbitMQ infrastructure needed; lease TTL handles worker crashes

**Alternatives Rejected**: Celery (infrastructure complexity), PostgreSQL advisory locks (not designed for queues), no locking (race conditions on duplicate processing)

**Evidence**: `app/workers/queue.py` uses Redis list operations; `app/cache/job_state.py` implements lease acquisition; `app/workers/config.py` sets `JOB_TIMEOUT_SECONDS = 300`

**When to Revisit**:

- [ ] Horizontal scaling requires dedicated message broker
- [ ] Job priority queues needed
- [ ] Dead letter queue functionality required

---

### AD-009: Repository Pattern for Database Access

**Date**: [RETROACTIVE - Estimated: Project Start]

**Decision**: Generic `BaseRepository[ModelType]` with typed subclasses per entity; flush-based (not commit) for transaction control at service layer

**Rationale**: Clean separation between business logic and data access; type-safe queries via generics; explicit transaction boundaries at API/worker layer; testable via repository injection

**Alternatives Rejected**: Raw SQL (no type safety), ActiveRecord pattern (tight coupling), direct ORM usage (scattered queries, unclear boundaries)

**Evidence**: `app/db/repositories/base.py` defines `BaseRepository(Generic[ModelType])`; all repositories use `await session.flush()` not `commit()`; transactions committed at API route level

**When to Revisit**:

- [ ] Repository abstraction adds unnecessary indirection
- [ ] Complex queries need raw SQL escape hatch
- [ ] CQRS pattern needed for read/write separation

---

### AD-010: ContextVar-Based Correlation ID

**Date**: [RETROACTIVE - Estimated: Project Start]

**Decision**: Python `ContextVar` holds correlation ID; middleware injects at API boundary; propagated to workers via `IngestionJob.correlation_id` field

**Rationale**: Async-safe (propagates across await boundaries); enables request tracing through entire flow; structured logging includes correlation ID automatically; no signature pollution

**Alternatives Rejected**: Thread-local (not async-safe), explicit parameter passing (pollutes every function signature), no tracing (debugging nightmare in async systems)

**Evidence**: `app/core/logging.py` defines `_correlation_id_var: ContextVar[str]`; `app/api/middleware/correlation.py` injects from header or generates UUID; `IngestionJob.correlation_id` persists for worker restoration

**When to Revisit**:

- [ ] Distributed tracing (OpenTelemetry) adopted
- [ ] Need trace/span hierarchy beyond correlation ID
- [ ] Cross-service tracing required

---

## Patterns & Conventions

### Pattern: Correlation ID Propagation

**Observed In**: `app/core/logging.py`, `app/api/middleware/correlation.py`, `app/db/models/ingestion_job.py`

**Problem**: Tracing a request through async API → background worker → database operations requires a stable identifier that survives await boundaries

**Solution**: ContextVar set at API entry, included in all logs via structlog processor, persisted in job record for worker restoration

**Code Example**:

```python
# app/core/logging.py
_correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")

def set_correlation_id(correlation_id: str) -> None:
    _correlation_id_var.set(correlation_id)

def get_correlation_id() -> str:
    return _correlation_id_var.get()

def _add_correlation_id(logger: Any, method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    correlation_id = get_correlation_id()
    if correlation_id:
        event_dict["correlation_id"] = correlation_id
    return event_dict
```

**Gotcha**: Worker must explicitly restore correlation ID from job record before processing; it's not automatic.

---

### Pattern: Stable Sort for Retrieval Determinism

**Observed In**: `app/retrieval/service.py`

**Problem**: FAISS returns results by distance, but ties (equal distances) can produce non-deterministic ordering, causing flaky tests and inconsistent user experience

**Solution**: Secondary sort key on `chunk_id` (lexicographic) ensures identical queries always return identical result ordering

**Code Example**:

```python
# app/retrieval/service.py
def _stable_sort(results: list[SearchResult]) -> list[SearchResult]:
    # Primary: score DESC, Secondary: chunk_id ASC (deterministic tie-break)
    return sorted(results, key=lambda r: (-r.score, r.chunk_id))
```

**Gotcha**: If chunk IDs are UUIDs, lexicographic sort may not match creation order. This is intentional for determinism, not chronological ordering.

---

### Pattern: Citation Validation (No Hallucinations)

**Observed In**: `app/generation/validators.py`, `app/generation/service.py`

**Problem**: LLMs may cite chunk IDs that don't exist in the retrieved context (hallucinated citations), undermining trust

**Solution**: Validate every `citation.chunk_id` against the set of actually retrieved chunk IDs before returning response

**Code Example**:

```python
# app/generation/validators.py
def validate_citations_match_chunks(
    response: GenerationResponse,
    retrieved_chunk_ids: set[str],
) -> None:
    for citation in response.citations:
        if citation.chunk_id not in retrieved_chunk_ids:
            raise HallucinatedCitationError(
                cited_id=citation.chunk_id,
                valid_ids=retrieved_chunk_ids,
            )
```

**Gotcha**: Validation happens after JSON parsing; malformed JSON fails earlier with `MalformedLLMOutputError`.

---

### Pattern: Multi-Layer Cache with Version Keys

**Observed In**: `app/cache/keys.py`, `app/cache/embedding_cache.py`, `app/cache/query_cache.py`

**Problem**: Cache invalidation across embedding model versions; stale embeddings from old model served with new model queries

**Solution**: All cache keys include `model_version`; separate TTLs per cache type; version-aware invalidation on reindex

**Code Example**:

```python
# app/cache/keys.py
def embedding_key(content_hash: str, model_version: str) -> str:
    return f"rag:emb:{model_version}:{content_hash}"

def query_cache_key(query: str, model_version: str, top_k: int) -> str:
    query_hash = _hash_text(query)
    return f"rag:query:{model_version}:{query_hash}:{top_k}"
```

**Gotcha**: Changing `top_k` parameter invalidates cache even for same query; intentional for correctness.

---

### Pattern: Atomic FAISS Persistence

**Observed In**: `app/retrieval/faiss_manager.py`

**Problem**: Crash during FAISS index write can corrupt the index file, requiring full rebuild

**Solution**: Write to temporary file, fsync, then atomic rename; corruption triggers automatic rebuild from stored embeddings

**Code Example**:

```python
# app/retrieval/faiss_manager.py (conceptual)
def _persist(self) -> None:
    tmp_path = self._index_path.with_suffix(".tmp")
    faiss.write_index(self._index, str(tmp_path))
    tmp_path.replace(self._index_path)  # atomic rename
```

**Gotcha**: `_rebuild_from_db()` is currently a stub — it only calls `_create_new_index()` and does NOT reload embeddings from the PostgreSQL `chunks` table. On corrupt index, all previously indexed vectors are dropped silently. Recovery requires a full manual re-index via `FAISSManager.rebuild_from_embeddings()`. See R2 in `docs/architecture/rag-ingestion-pipeline.md`.

---

## Gotchas for Claude

1. **No pip/requirements.txt**: Use `uv` exclusively; `pyproject.toml` is single dependency source. Commands: `uv add`, `uv sync`, `uv run`.

2. **Ingestion is async**: `/ingest` returns `job_id` immediately; actual processing runs in background worker. Poll `/jobs/{job_id}` for status.

3. **Idempotency by content hash**: Same document content always produces identical chunks. Re-uploads return existing `job_id` with `duplicate: true`.

4. **No hallucinated citations**: If `citation.chunk_id` not in retrieved set, `HallucinatedCitationError` raised. Response rejected, not silently returned.

5. **Insufficient context handling**: If no relevant chunks above threshold, return `insufficient_context: true` with `confidence: 0.0`. Never fabricate answers.

6. **FAISS single-node**: MVP assumes single instance. No distributed FAISS. Rebuild strategy via `app/retrieval/reindex.py`.

7. **Cache keys include model version**: Changing embedding model version does NOT require manual cache invalidation; keys are isolated by version.

8. **All schema changes via Alembic**: No runtime `Base.metadata.create_all()`. Use `uv run alembic revision --autogenerate -m "message"` then `uv run alembic upgrade head`.

9. **Flush not commit in repositories**: Repositories use `await session.flush()`. Transaction commit happens at API route or worker level.

10. **Pool pre_ping=True**: Connection pool validates connections before use. Important for long-lived pools; prevents "connection closed" errors.

11. **Generation seed=42**: Deterministic LLM output for reproducibility. Set in `app/core/config.py`. Disable by setting `generation_seed: null`.

12. **Strict schema validation**: `generation_reject_malformed_output=True` by default. Malformed LLM output raises error instead of returning fallback.

13. **Asyncpg enum creation requires raw SQL**: SQLAlchemy's `Enum.create(checkfirst=True)` does NOT work with asyncpg driver. Use raw SQL `op.execute("CREATE TYPE ... AS ENUM (...)")` in migrations and set `create_type=False` on model Enum columns. See `alembic/versions/001_initial_schema.py` for pattern.

14. **Orphaned PENDING jobs on queue failure**: `IngestionService` commits Document + Job to PostgreSQL before writing to Redis. If `RPUSH rag:queue:ingestion` fails after commit, the job row exists with `status=PENDING` but no worker will ever dequeue it. No reconciliation loop exists. See R1 in `docs/architecture/rag-ingestion-pipeline.md`.

15. **FAISS exceptions are silently swallowed in the worker**: In `process_ingestion_job`, the `try/except` around FAISS `add_vectors` logs a `WARNING` and continues — it does NOT abort the chunk loop. Chunks end up in PostgreSQL without a `faiss_index_id` and are permanently non-retrievable until a manual re-index. See R3 in `docs/architecture/rag-ingestion-pipeline.md`.

16. **No content size guard on Redis queue payload**: The full document content string is serialized into the `RPUSH` payload. No maximum size check is performed. Large documents can exceed `maxmemory` limits silently. See R4 in `docs/architecture/rag-ingestion-pipeline.md`.

17. **`rag:job:{job_id}` key is defined but never written**: `app/cache/keys.py` defines `job_state_key()` returning `rag:job:{job_id}`, but no ingestion code writes to this key. It appears to be a placeholder for a future job-state caching feature. Do not assume it contains current job state.

18. **`_next_id` in-memory only**: `FAISSManager._next_id` is initialized from `index.ntotal` on load, which is correct when the persisted index is current. If `faiss_persist_after_writes=False`, vectors added since the last persist are lost on restart and `_next_id` will collide with orphaned FAISS IDs. See R5 in `docs/architecture/rag-ingestion-pipeline.md`.

---

## Performance Baselines

| Metric | Baseline | Notes |
|--------|----------|-------|
| Ingestion throughput | TO BE MEASURED | Documents/minute for 10KB documents |
| Embedding latency | TO BE MEASURED | p50/p95/p99 for single text embedding |
| Retrieval latency | TO BE MEASURED | p50/p95/p99 for top-5 query (cold/warm cache) |
| Generation latency | TO BE MEASURED | p50/p95/p99 end-to-end (retrieval + LLM) |
| FAISS index size | TO BE MEASURED | Bytes per 1000 chunks (1536-dim embeddings) |
| Redis memory | TO BE MEASURED | Bytes per cached embedding |

---

## Architecture Documents

| Document           | Path                                           | Description                                                                                                                                                       |
|--------------------|------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Ingestion Pipeline | `docs/architecture/rag-ingestion-pipeline.md` | Full 20-step pipeline map, Mermaid diagrams, DB/Redis/FAISS interaction tables, 8 architectural risks, 14 failure points. Generated 2026-06-13 at commit `2a0110b`. |

---

## Future Considerations

*Extracted from CLAUDE.md "MVP Constraints" - explicitly out of scope for MVP:*

- [ ] **Authentication/Authorization**: No auth layer; single-tenant only
- [ ] **Multi-tenancy**: No tenant isolation; single namespace
- [ ] **Hybrid search**: No keyword + vector combination; vector-only
- [ ] **Agent frameworks**: No LangChain/LlamaIndex; custom implementation
- [ ] **UI**: No frontend; API-only
- [ ] **Fine-tuning**: No model fine-tuning; off-the-shelf embeddings/LLMs
- [ ] **Evaluation dashboards**: No automated retrieval/generation quality metrics
- [ ] **Cost tracking**: No token/API cost monitoring
- [ ] **Horizontal scaling**: FAISS single-node; no sharding strategy

---

## Configuration Reference

| Setting | Default | Location |
|---------|---------|----------|
| `CHUNK_SIZE` | 1000 | `app/ingestion/chunker.py` |
| `CHUNK_OVERLAP` | 200 | `app/ingestion/chunker.py` |
| `retrieval_top_k_default` | 5 | `app/core/config.py` |
| `retrieval_top_k_max` | 50 | `app/core/config.py` |
| `retrieval_similarity_threshold` | 0.0 | `app/core/config.py` |
| `generation_temperature` | 0.0 | `app/core/config.py` |
| `generation_seed` | 42 | `app/core/config.py` |
| `generation_max_retries` | 2 | `app/core/config.py` |
| `JOB_TIMEOUT_SECONDS` | 300 | `app/workers/config.py` |
| `MAX_RETRY_ATTEMPTS` | 3 | `app/workers/config.py` |
| `EMBEDDING_CACHE_TTL` | 30 days (2592000s) | `app/cache/embedding_cache.py` |
| `QUERY_CACHE_TTL` | 1 hour (3600s) | `app/cache/query_cache.py` |
| `IDEMPOTENCY_TTL` | 7 days (604800s) | `app/cache/idempotency.py` |
