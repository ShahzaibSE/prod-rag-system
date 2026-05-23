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

## Project Documentation

### memory.md (Architectural Memory)

**Location**: `./memory.md`

**Purpose**: Documents architecture decisions, patterns, edge cases, and learnings specific to this RAG system.

**When to Read**:

- Before making architectural changes
- When proposing new patterns or approaches
- When encountering design questions similar to past decisions
- At start of major feature development

**When to Update** (suggest to user):

- After making architecture decisions (add AD-XXX entry)
- After discovering edge cases with solutions
- After establishing new project-specific patterns
- After performance optimizations (document metrics)
- After rejecting an alternative approach (document why)

**Contents**:

- **Architecture Decisions** (AD-XXX): Major technical choices with rationale, alternatives rejected, and "when to revisit" criteria
- **Patterns & Conventions**: Project-specific implementations (correlation ID propagation, embedding versioning, etc.)
- **Edge Cases & Learnings**: Discovered issues and their solutions
- **Performance Baselines**: Measured metrics for key operations
- **Gotchas**: Common mistakes to avoid

**Claude's Rules for memory.md**:

1. Read memory.md before architectural discussions
2. Reference existing decisions by ID (e.g., "Per AD-003...")
3. Check for existing patterns before proposing new ones
4. Suggest memory.md updates when decisions are made
5. Flag contradictions between proposals and documented decisions
6. Never contradict memory.md without explicit user override and rationale

**When memory.md Conflicts with Request**:

If a user request conflicts with a documented decision:

1. Flag the conflict explicitly
2. Quote the relevant memory.md section (AD-XXX)
3. Ask: "Should we override this decision, or adjust the approach?"
4. If overriding, suggest updating memory.md with revised decision and new rationale

### state.md (Current Project State)

**Location**: `./state.md`

**Purpose**: Tracks current task, blockers, next actions, and recent work.

**When to Read**:

- At start of work session (resume context)
- When asked about project status
- Before suggesting next steps

**When to Update** (suggest to user):

- After completing subtasks
- When discovering blockers
- At end of work session
- When switching between major tasks

**Contents**:

- **Current Task**: Active work with progress tracking
- **Active Work**: What's happening in Terminal 1/Terminal 2
- **Blockers**: Issues preventing progress with workarounds
- **Next Actions**: Immediate next steps
- **Recent Completions**: Last 5-10 completed items

**Claude's Rules for state.md**:

1. Read state.md at start of Terminal 1 sessions (execution context)
2. Suggest state.md updates after task progress
3. Reference blockers when proposing solutions
4. Use "Next Actions" to guide work prioritization

### Key Difference

- **memory.md** = "Why did we do X?" (long-term architectural knowledge, rarely changes)
- **state.md** = "What's happening now?" (short-term task tracking, changes daily)

**Workflow Integration**:

1. **Planning Session** (Terminal 2): Read memory.md → Check past decisions → Generate new plan → Suggest memory.md update
2. **Execution Session** (Terminal 1): Read state.md → Resume work → Update progress → Suggest state.md update
3. **After Major Work**: Update both (state.md for completion, memory.md if decisions made)
