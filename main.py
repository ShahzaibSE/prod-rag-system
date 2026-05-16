from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import settings
from app.core.logging import configure_logging, get_logger

configure_logging(level=settings.log_level, log_format=settings.log_format)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("application_starting", version="0.1.0")

    # Initialize Redis
    from app.cache.client import get_redis, ping_redis

    get_redis()
    redis_ok = await ping_redis()
    logger.info("redis_status", connected=redis_ok)

    yield

    logger.info("application_stopping")
    from app.cache.client import close_redis

    await close_redis()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Production RAG System",
        version="0.1.0",
        description="Backend-first production RAG system with structured LLM output",
        lifespan=lifespan,
    )

    from app.api.middleware.correlation import CorrelationIDMiddleware
    from app.api.middleware.logging import RequestLoggingMiddleware

    # Middleware registration order: correlation runs first (outer), logging runs inner
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(CorrelationIDMiddleware)

    from app.api.routes import generate, ingest, jobs, query

    app.include_router(ingest.router)
    app.include_router(jobs.router)
    app.include_router(query.router)
    app.include_router(generate.router)

    @app.get("/health", tags=["health"])
    async def health_check():
        from app.cache.client import ping_redis

        redis_ok = await ping_redis()
        return {"status": "ok", "redis": "ok" if redis_ok else "unavailable"}

    return app


app = create_app()
