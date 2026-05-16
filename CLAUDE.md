# CLAUDE.md

## Project Overview

Backend-first, production-oriented Retrieval-Augmented Generation (RAG) system built with clean architecture principles. Implements asynchronous document ingestion, deterministic chunking, model-agnostic embeddings, and structured LLM output with citations.

## Technology Stack

- Python 3.13
- uv (project and dependency manager)
- FastAPI (async-first API framework)
- PostgreSQL (document/chunk metadata, ingestion status, embedding model versioning)
- SQLAlchemy 2.x (async ORM)
- Alembic (database migrations)
- FAISS (local persistent vector store for similarity search only)
- Redis (ingestion job state, idempotency keys, embedding cache, query result cache)
- Uvicorn (ASGI server)
- Pytest (testing framework)

## Directory Structure

```
app/
  api/           # FastAPI routes and request/response models
  ingestion/     # Document ingestion pipeline
  retrieval/     # Vector search and context retrieval
  generation/    # LLM interaction and response generation
  embeddings/    # Model-agnostic embedding abstraction layer
  db/            # SQLAlchemy models, async sessions, repositories
  cache/         # Redis client and caching logic
  workers/       # Background job processing
  core/          # Config, exceptions, shared utilities
main.py          # Application entrypoint
tests/           # Pytest test suite
alembic/         # Database migration scripts
pyproject.toml   # Single source of dependency truth
```

## Coding Conventions

- Full type hints on all functions, methods, and variables
- Google-style docstrings for all public interfaces
- Explicit error handling; no silent failures
- No hidden global state
- Clear layer separation: ingestion, retrieval, generation, embeddings, db, cache
- Deterministic behavior for identical inputs
- Embedding logic abstracted behind a clean interface (must support adding models without refactoring retrieval)
- SQLAlchemy async sessions only; no raw SQL in business logic
- All schema changes via Alembic migrations; no runtime table auto-creation
- Structured LLM output: `answer`, `citations` (chunk-level), `confidence`
- Stable sorting rules enforced for retrieval (tie-break by chunk_id)
- Structured LLM output validated against explicit schema before returning

## Testing Requirements

- Unit tests for deterministic chunking
- Integration tests for ingestion → retrieval flow
- Validation tests for structured LLM output schema
- Idempotency tests for duplicate ingestion
- Retrieval determinism tests (identical queries return identical chunk IDs)
- Cache behavior tests (Redis layer)

## Observability

- Structured JSON logging
- Correlation ID per ingestion job and query
- Explicit logging of embedding model version
- Clear error categorization (transient vs fatal)
- Correlation ID propagated across API → worker → retrieval → generation

## Embedding Versioning

- Embedding model version stored per chunk
- Retrieval filtered by embedding version
- Model upgrades require explicit re-indexing strategy

## Failure Semantics

- Background workers must implement retry with backoff for transient failures
- Fatal ingestion errors must be persisted with status
- No silent job drops

## Key Commands

- `uv add <package>` — Add dependency
- `uv sync` — Sync dependencies from pyproject.toml
- `uv run uvicorn main:app --reload` — Start API server
- `uv run pytest` — Run test suite
- `uv run alembic upgrade head` — Apply database migrations
- `uv run alembic revision --autogenerate -m "message"` — Generate migration

## Important Notes

- **No pip/requirements.txt**: Use uv exclusively; pyproject.toml is the single dependency source
- **Ingestion is async**: `/ingest` returns immediately; indexing runs in background via Redis coordination
- **Idempotency**: Same document produces identical chunks; duplicate uploads do not re-index
- **Retrieval determinism**: Configurable top-K; identical queries return identical results
- **No hallucinated citations**: If no relevant chunks found, return "insufficient context"
- **Explicit uncertainty**: Always admit when confidence is low
- **MVP constraints**: No auth, no multi-tenancy, no hybrid search, no agent frameworks, no UI, no fine-tuning, no evaluation dashboards, no cost tracking, no horizontal scaling
- **DB separation**: PostgreSQL for metadata only; FAISS for vector similarity only; Redis for coordination/caching only
- FAISS assumed single-node for MVP; index rebuild strategy must be explicit
- Redis cache keys must include embedding model version
