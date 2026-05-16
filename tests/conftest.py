import pytest
from unittest.mock import AsyncMock, MagicMock


@pytest.fixture
def mock_redis(mocker):
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock(return_value=True)
    redis.setex = AsyncMock(return_value=True)
    redis.delete = AsyncMock(return_value=1)
    redis.ping = AsyncMock(return_value=True)
    redis.rpush = AsyncMock(return_value=1)
    redis.blpop = AsyncMock(return_value=None)

    # Patch at every import site (from app.cache.client import get_redis)
    for module in [
        "app.cache.client",
        "app.cache.embedding_cache",
        "app.cache.query_cache",
        "app.cache.job_state",
        "app.cache.idempotency",
        "app.workers.queue",
        "app.retrieval.reindex",
    ]:
        mocker.patch(f"{module}.get_redis", return_value=redis)
    return redis


@pytest.fixture
def sample_text():
    return "This is a sample document for testing. " * 50


@pytest.fixture
def sample_embedding():
    return [0.1] * 1536
