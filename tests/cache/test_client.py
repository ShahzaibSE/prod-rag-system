import pytest


@pytest.mark.asyncio
async def test_ping_redis_success(mock_redis):
    mock_redis.ping.return_value = True

    from app.cache.client import ping_redis

    result = await ping_redis()
    assert result is True


@pytest.mark.asyncio
async def test_ping_redis_failure(mock_redis):
    mock_redis.ping.side_effect = Exception("Connection refused")

    from app.cache.client import ping_redis

    result = await ping_redis()
    assert result is False


def test_get_redis_returns_client(mock_redis):
    from app.cache.client import get_redis

    redis = get_redis()
    assert redis is not None
