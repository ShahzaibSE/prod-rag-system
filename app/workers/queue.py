import json

from app.cache.client import get_redis

INGESTION_QUEUE_KEY = "rag:queue:ingestion"
LEASE_TTL_SECONDS = 360  # JOB_TIMEOUT_SECONDS + 60s buffer


async def enqueue_ingestion_job(job_id: str, content: str, document_id: str) -> None:
    redis = get_redis()
    payload = json.dumps({"job_id": job_id, "content": content, "document_id": document_id})
    await redis.rpush(INGESTION_QUEUE_KEY, payload)


async def dequeue_ingestion_job(timeout: int = 5) -> dict | None:
    redis = get_redis()
    result = await redis.blpop(INGESTION_QUEUE_KEY, timeout=timeout)
    if result is None:
        return None
    _, payload = result
    return json.loads(payload)


async def acquire_job_lease(job_id: str) -> bool:
    redis = get_redis()
    lease_key = f"rag:lease:{job_id}"
    result = await redis.set(lease_key, "1", nx=True, ex=LEASE_TTL_SECONDS)
    return result is not None


async def release_job_lease(job_id: str) -> None:
    redis = get_redis()
    lease_key = f"rag:lease:{job_id}"
    await redis.delete(lease_key)
