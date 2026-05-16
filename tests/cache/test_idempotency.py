import pytest
from unittest.mock import AsyncMock


@pytest.mark.asyncio
async def test_check_and_set_idempotency_new_entry(mock_redis):
    mock_redis.get.return_value = None

    from app.cache.idempotency import check_and_set_idempotency

    result = await check_and_set_idempotency("hash123", "job-id-456")
    assert result is None
    mock_redis.setex.assert_called_once()


@pytest.mark.asyncio
async def test_check_and_set_idempotency_duplicate(mock_redis):
    mock_redis.get.return_value = b"existing-job-id"

    from app.cache.idempotency import check_and_set_idempotency

    result = await check_and_set_idempotency("hash123", "new-job-id")
    assert result == "existing-job-id"
    mock_redis.setex.assert_not_called()


@pytest.mark.asyncio
async def test_get_idempotency_returns_none_when_missing(mock_redis):
    mock_redis.get.return_value = None

    from app.cache.idempotency import get_idempotency

    result = await get_idempotency("nonexistent-hash")
    assert result is None


@pytest.mark.asyncio
async def test_get_idempotency_returns_job_id(mock_redis):
    mock_redis.get.return_value = b"my-job-id"

    from app.cache.idempotency import get_idempotency

    result = await get_idempotency("existing-hash")
    assert result == "my-job-id"
