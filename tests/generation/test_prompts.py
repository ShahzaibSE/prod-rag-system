from app.generation.prompts import SYSTEM_PROMPT, build_context_prompt
from app.retrieval.service import SearchResult


def _make_chunks() -> list[SearchResult]:
    return [
        SearchResult("chunk-abc", 0, "Python is a programming language.", 0.9, "v1", "doc-1"),
        SearchResult("chunk-xyz", 1, "FastAPI is a web framework.", 0.8, "v1", "doc-1"),
    ]


def test_build_context_prompt_returns_two_messages():
    chunks = _make_chunks()
    messages = build_context_prompt("What is Python?", chunks)
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"


def test_build_context_prompt_includes_chunk_ids():
    chunks = _make_chunks()
    messages = build_context_prompt("What is Python?", chunks)
    user_content = messages[1]["content"]
    assert "chunk-abc" in user_content
    assert "chunk-xyz" in user_content


def test_build_context_prompt_includes_chunk_content():
    chunks = _make_chunks()
    messages = build_context_prompt("What is Python?", chunks)
    user_content = messages[1]["content"]
    assert "Python is a programming language" in user_content
    assert "FastAPI is a web framework" in user_content


def test_build_context_prompt_includes_query():
    chunks = _make_chunks()
    query = "What is the meaning of life?"
    messages = build_context_prompt(query, chunks)
    user_content = messages[1]["content"]
    assert query in user_content


def test_system_prompt_instructs_only_use_provided_chunks():
    assert "ONLY" in SYSTEM_PROMPT or "only" in SYSTEM_PROMPT
    assert "chunk_id" in SYSTEM_PROMPT
