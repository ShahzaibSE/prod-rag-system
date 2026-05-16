from app.cache.client import get_redis
from app.cache.keys import idempotency_key

IDEMPOTENCY_TTL_SECONDS = 604800  # 7 days


async def set_idempotency(content_hash: str, job_id: str) -> None:
    redis = get_redis()
    await redis.setex(idempotency_key(content_hash), IDEMPOTENCY_TTL_SECONDS, job_id.encode())


async def get_idempotency(content_hash: str) -> str | None:
    redis = get_redis()
    data = await redis.get(idempotency_key(content_hash))
    if data is None:
        return None
    return data.decode()


async def check_and_set_idempotency(content_hash: str, job_id: str) -> str | None:
    """Returns existing job_id if duplicate, else sets entry and returns None."""
    existing = await get_idempotency(content_hash)
    if existing:
        return existing
    await set_idempotency(content_hash, job_id)
    return None
