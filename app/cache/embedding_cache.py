import struct

from app.cache.client import get_redis
from app.cache.keys import embedding_key

EMBEDDING_CACHE_TTL_SECONDS = 2592000  # 30 days


async def cache_embedding(
    content_hash: str, model_version: str, embedding: list[float]
) -> None:
    redis = get_redis()
    data = struct.pack(f"{len(embedding)}f", *embedding)
    await redis.setex(embedding_key(content_hash, model_version), EMBEDDING_CACHE_TTL_SECONDS, data)


async def get_cached_embedding(
    content_hash: str, model_version: str
) -> list[float] | None:
    redis = get_redis()
    data = await redis.get(embedding_key(content_hash, model_version))
    if data is None:
        return None
    count = len(data) // 4
    return list(struct.unpack(f"{count}f", data))
