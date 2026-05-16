from app.cache.keys import (
    embedding_key,
    idempotency_key,
    job_state_key,
    query_cache_key,
    reindex_lock_key,
)


def test_job_state_key_format():
    key = job_state_key("abc-123")
    assert key == "rag:job:abc-123"


def test_idempotency_key_format():
    key = idempotency_key("deadbeef")
    assert key == "rag:idem:deadbeef"


def test_embedding_key_includes_version():
    key = embedding_key("content_hash", "v1")
    assert "v1" in key
    assert "content_hash" in key
    assert key.startswith("rag:emb:")


def test_query_cache_key_includes_version_and_top_k():
    key = query_cache_key("what is AI?", "v1", 5)
    assert "v1" in key
    assert ":5" in key
    assert key.startswith("rag:query:")


def test_query_cache_key_deterministic():
    k1 = query_cache_key("same query", "v1", 10)
    k2 = query_cache_key("same query", "v1", 10)
    assert k1 == k2


def test_query_cache_key_differs_by_top_k():
    k1 = query_cache_key("query", "v1", 5)
    k2 = query_cache_key("query", "v1", 10)
    assert k1 != k2


def test_query_cache_key_differs_by_version():
    k1 = query_cache_key("query", "v1", 5)
    k2 = query_cache_key("query", "v2", 5)
    assert k1 != k2


def test_reindex_lock_key_format():
    key = reindex_lock_key("v1")
    assert key == "rag:reindex:lock:v1"
