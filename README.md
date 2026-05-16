# Production RAG System

Backend-first, production-oriented Retrieval-Augmented Generation (RAG) service built with FastAPI, PostgreSQL, Redis, and FAISS. The project emphasizes deterministic retrieval, asynchronous ingestion, structured LLM output, and clean layer boundaries between ingestion, embeddings, retrieval, generation, persistence, and cache infrastructure.

## Highlights

- Async FastAPI application with lifespan-managed Redis connectivity
- Document ingestion pipeline with idempotency protection and background job processing
- Deterministic text chunking with stable chunk hashes
- Model-agnostic embedding service with OpenAI provider implementation
- FAISS-backed vector retrieval with stable tie-breaking by `chunk_id`
- Structured generation responses with `answer`, `citations`, `confidence`, and insufficient-context handling
- Correlation ID propagation and structured JSON logging
- Async SQLAlchemy repositories and Alembic-managed schema migrations
- Redis-backed job queue, job leases, idempotency keys, embedding cache, and query cache
- Broad automated test coverage across API, ingestion, retrieval, generation, cache, workers, and persistence layers

## Architecture

```text
Client
  |
  v
FastAPI API
  |- /ingest   -> IngestionService -> PostgreSQL metadata + Redis queue
  |- /jobs     -> IngestionJobRepository
  |- /query    -> EmbeddingService -> FAISS -> ChunkRepository -> Query cache
  '- /generate -> RetrievalService -> GenerationService -> validated structured output

Background Worker
  -> Redis queue
  -> deterministic chunking
  -> embeddings
  -> PostgreSQL chunk persistence
  -> FAISS index updates
```

### Implemented modules

- `app/api/`: FastAPI routes, schemas, and middleware
- `app/ingestion/`: deterministic chunker and ingestion orchestration
- `app/retrieval/`: FAISS index management, similarity search, and rebuild hooks
- `app/generation/`: prompt construction, response schemas, validation, and provider abstraction
- `app/embeddings/`: embedding interfaces, factory, service, and OpenAI provider
- `app/db/`: async session management, SQLAlchemy models, and repositories
- `app/cache/`: Redis client, key builders, idempotency, job state, embedding cache, and query cache
- `app/workers/`: queue handling, retry logic, failure classification, and ingestion worker loop

## Request Flow

### Ingestion

1. `POST /ingest` accepts a file upload.
2. Content is hashed for idempotency.
3. Existing Redis and database records are checked to avoid duplicate indexing.
4. A document row and ingestion job are persisted.
5. The worker consumes the queued job, chunks text deterministically, generates embeddings, stores chunk metadata, and updates the FAISS index.

### Retrieval

1. `POST /query` embeds the incoming query.
2. FAISS returns nearest vector IDs for the active embedding model version.
3. Chunk metadata is loaded from PostgreSQL.
4. Results are thresholded and sorted deterministically by score, then `chunk_id`.
5. The serialized result set is cached in Redis with the embedding model version in the key.

### Generation

1. `POST /generate` performs retrieval first.
2. Retrieved chunks are formatted into a context prompt.
3. The LLM provider returns JSON.
4. Pydantic validates the schema.
5. Citation validation rejects references to chunks that were not retrieved.
6. If no relevant chunks are found, the system returns an insufficient-context response instead of hallucinating citations.

## API Surface

### `GET /health`

Returns application and Redis health status.

### `POST /ingest`

Uploads a document and returns:

- `job_id`
- `status`
- `duplicate`
- `message`

### `GET /jobs/{job_id}`

Returns job lifecycle state, retry count, and failure metadata when present.

### `POST /query`

Request body:

```json
{
  "query": "What does the system guarantee about retrieval determinism?",
  "top_k": 5
}
```

Response includes matching chunks, scores, model version, and total hits.

### `POST /generate`

Request body:

```json
{
  "query": "Summarize the ingestion pipeline and cite supporting chunks.",
  "top_k": 5
}
```

Response includes:

- `answer`
- `citations`
- `confidence`
- `insufficient_context`
- `chunks_retrieved`

## Tech Stack

- Python 3.12+
- FastAPI
- SQLAlchemy 2.x async ORM
- Alembic
- PostgreSQL
- Redis
- FAISS
- OpenAI API
- Structlog
- Pytest
- uv

## Project Layout

```text
app/
  api/
  cache/
  core/
  db/
  embeddings/
  generation/
  ingestion/
  retrieval/
  workers/
alembic/
tests/
main.py
pyproject.toml
```

## Getting Started

### 1. Install dependencies

```bash
uv sync
```

### 2. Configure environment

Create `.env` from `.env.example` and provide values for:

- PostgreSQL connection settings
- Redis connection settings
- `OPENAI_API_KEY`
- embedding model configuration
- FAISS storage path

### 3. Apply database migrations

```bash
uv run alembic upgrade head
```

### 4. Start the API

```bash
uv run uvicorn main:app --reload
```

### 5. Run the worker

This repository includes the worker implementation in `app/workers/ingestion_worker.py`. Run it with your preferred async entrypoint, for example from a small launcher module or an interactive `uv run python` session that awaits `run_worker()`.

## Testing

Run the full test suite with:

```bash
uv run pytest
```

The repository currently includes 21 test files covering:

- API routes
- deterministic chunking
- retrieval and FAISS behavior
- generation schema validation
- embedding abstractions
- database models and repositories
- Redis cache and queue helpers
- worker behavior and failure handling
- correlation ID and logging middleware

## Design Principles

- Deterministic behavior for identical inputs
- No silent failures in ingestion or generation
- Clear separation of concerns across layers
- Version-aware embeddings and cache keys
- Structured, validated LLM output before returning to clients
- Explicit insufficient-context behavior when citations cannot be grounded

## Current Notes

- The application is already structured for production-oriented concerns, but deployment, authentication, and multi-tenant concerns are intentionally out of scope for this MVP.
- FAISS persistence is implemented locally and keyed by embedding model version.
- The worker includes retry and lease handling for transient failures, with fatal failures persisted to job state.

## Development Commands

```bash
uv sync
uv run uvicorn main:app --reload
uv run pytest
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "message"
```
