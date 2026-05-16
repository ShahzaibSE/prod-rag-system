import json
import pytest


@pytest.mark.asyncio
async def test_set_and_get_job_state(mock_redis):
    state = {"status": "PROCESSING", "retry_count": 0}
    mock_redis.get.return_value = json.dumps(state).encode()

    from app.cache.job_state import get_job_state, set_job_state

    await set_job_state("job-1", state)
    mock_redis.setex.assert_called_once()

    result = await get_job_state("job-1")
    assert result == state


@pytest.mark.asyncio
async def test_get_job_state_returns_none_when_missing(mock_redis):
    mock_redis.get.return_value = None

    from app.cache.job_state import get_job_state

    result = await get_job_state("nonexistent-job")
    assert result is None


@pytest.mark.asyncio
async def test_delete_job_state(mock_redis):
    from app.cache.job_state import delete_job_state

    await delete_job_state("job-1")
    mock_redis.delete.assert_called_once()
