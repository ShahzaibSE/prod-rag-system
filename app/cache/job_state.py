import json
from typing import Any

from app.cache.client import get_redis
from app.cache.keys import job_state_key

JOB_STATE_TTL_SECONDS = 86400  # 24 hours


async def set_job_state(job_id: str, state: dict[str, Any]) -> None:
    redis = get_redis()
    await redis.setex(job_state_key(job_id), JOB_STATE_TTL_SECONDS, json.dumps(state))


async def get_job_state(job_id: str) -> dict[str, Any] | None:
    redis = get_redis()
    data = await redis.get(job_state_key(job_id))
    if data is None:
        return None
    return json.loads(data)


async def delete_job_state(job_id: str) -> None:
    redis = get_redis()
    await redis.delete(job_state_key(job_id))
