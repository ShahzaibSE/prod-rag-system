from redis.asyncio import ConnectionPool, Redis

from app.core.logging import get_logger

logger = get_logger(__name__)

_redis_pool: ConnectionPool | None = None
_redis_client: Redis | None = None


def get_redis_pool() -> ConnectionPool:
    global _redis_pool
    if _redis_pool is None:
        from app.core.config import settings

        _redis_pool = ConnectionPool.from_url(
            settings.redis_url,
            max_connections=50,
            decode_responses=False,
        )
    return _redis_pool


def get_redis() -> Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis(connection_pool=get_redis_pool())
    return _redis_client


async def close_redis() -> None:
    global _redis_client, _redis_pool
    if _redis_client:
        await _redis_client.aclose()
        _redis_client = None
    if _redis_pool:
        await _redis_pool.aclose()
        _redis_pool = None


async def ping_redis() -> bool:
    try:
        redis = get_redis()
        await redis.ping()
        return True
    except Exception as exc:
        logger.error("redis_ping_failed", error=str(exc))
        return False
