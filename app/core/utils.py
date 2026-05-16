import hashlib
import uuid
from datetime import UTC, datetime


def generate_correlation_id() -> str:
    return str(uuid.uuid4())


def sha256_hash(content: str | bytes) -> str:
    if isinstance(content, str):
        content = content.encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def now_utc() -> datetime:
    return datetime.now(UTC)


def iso8601_now() -> str:
    return now_utc().isoformat()
