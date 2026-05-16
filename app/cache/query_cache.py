import json
from typing import Any

from app.cache.client import get_redis
from app.cache.keys import query_cache_key

QUERY_CACHE_TTL_SECONDS = 3600  # 1 hour


async def cache_query_result(
    query: str, model_version: str, top_k: int, result: Any
) -> None:
    redis = get_redis()
    await redis.setex(
        query_cache_key(query, model_version, top_k),
        QUERY_CACHE_TTL_SECONDS,
        json.dumps(result),
    )


async def get_cached_query_result(
    query: str, model_version: str, top_k: int
) -> Any | None:
    redis = get_redis()
    data = await redis.get(query_cache_key(query, model_version, top_k))
    if data is None:
        return None
    return json.loads(data)


async def invalidate_query_cache_for_version(model_version: str) -> int:
    redis = get_redis()
    pattern = f"rag:query:{model_version}:*"
    count = 0
    async for key in redis.scan_iter(pattern):
        await redis.delete(key)
        count += 1
    return count
