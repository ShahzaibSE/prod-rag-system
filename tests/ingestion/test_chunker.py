import pytest

from app.ingestion.chunker import CHUNK_OVERLAP, CHUNK_SIZE, TextChunk, chunk_text


def test_empty_text_returns_no_chunks():
    assert chunk_text("") == []


def test_single_chunk_when_text_fits():
    text = "Short text."
    chunks = chunk_text(text)
    assert len(chunks) == 1
    assert chunks[0].content == text
    assert chunks[0].chunk_index == 0
    assert chunks[0].start_char == 0
    assert chunks[0].end_char == len(text)


def test_multiple_chunks_for_long_text():
    text = "x" * 2500
    chunks = chunk_text(text, chunk_size=1000, chunk_overlap=200)
    assert len(chunks) > 1


def test_chunk_overlap_applied():
    text = "a" * 1500
    chunks = chunk_text(text, chunk_size=1000, chunk_overlap=200)
    assert len(chunks) == 2
    # Second chunk should start at 1000 - 200 = 800
    assert chunks[1].start_char == 800


def test_deterministic_chunking_100_iterations():
    text = "The quick brown fox jumps over the lazy dog. " * 100
    first_result = chunk_text(text)
    for _ in range(99):
        result = chunk_text(text)
        assert result == first_result


def test_chunk_order_is_sequential():
    text = "word " * 500
    chunks = chunk_text(text)
    for i, chunk in enumerate(chunks):
        assert chunk.chunk_index == i


def test_chunk_content_hash_is_deterministic():
    text = "consistent content"
    chunks1 = chunk_text(text)
    chunks2 = chunk_text(text)
    for c1, c2 in zip(chunks1, chunks2):
        assert c1.content_hash == c2.content_hash


def test_exact_chunk_size_boundary():
    text = "x" * CHUNK_SIZE
    chunks = chunk_text(text)
    assert len(chunks) == 1
    assert chunks[0].content == text


def test_chunks_cover_entire_text():
    text = "word " * 300
    chunks = chunk_text(text)
    # Verify the first and last chunks capture start and end
    assert chunks[0].start_char == 0
    assert chunks[-1].end_char == len(text)


def test_single_character_text():
    chunks = chunk_text("x")
    assert len(chunks) == 1
    assert chunks[0].content == "x"
