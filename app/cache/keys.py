import hashlib


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def job_state_key(job_id: str) -> str:
    return f"rag:job:{job_id}"


def idempotency_key(content_hash: str) -> str:
    return f"rag:idem:{content_hash}"


def embedding_key(content_hash: str, model_version: str) -> str:
    return f"rag:emb:{model_version}:{content_hash}"


def query_cache_key(query: str, model_version: str, top_k: int) -> str:
    query_hash = _hash_text(query)
    return f"rag:query:{model_version}:{query_hash}:{top_k}"


def reindex_lock_key(version: str) -> str:
    return f"rag:reindex:lock:{version}"
