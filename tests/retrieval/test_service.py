import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.retrieval.service import SearchResult, _apply_threshold, _stable_sort, _validate_top_k


def test_validate_top_k_clamps_to_max():
    result = _validate_top_k(100)
    from app.core.config import settings

    assert result == settings.retrieval_top_k_max


def test_validate_top_k_raises_for_zero():
    with pytest.raises(ValueError):
        _validate_top_k(0)


def test_validate_top_k_raises_for_negative():
    with pytest.raises(ValueError):
        _validate_top_k(-1)


def test_validate_top_k_valid_value():
    result = _validate_top_k(5)
    assert result == 5


def test_apply_threshold_filters_below():
    results = [
        SearchResult("id1", 0, "content1", 0.8, "v1", "doc1"),
        SearchResult("id2", 1, "content2", 0.3, "v1", "doc1"),
        SearchResult("id3", 2, "content3", 0.6, "v1", "doc1"),
    ]
    filtered = _apply_threshold(results, 0.5)
    assert len(filtered) == 2
    scores = [r.score for r in filtered]
    assert all(s >= 0.5 for s in scores)


def test_stable_sort_score_desc_then_chunk_id_asc():
    results = [
        SearchResult("id-z", 0, "c", 0.8, "v1", "doc1"),
        SearchResult("id-a", 1, "c", 0.8, "v1", "doc1"),
        SearchResult("id-m", 2, "c", 0.9, "v1", "doc1"),
    ]
    sorted_results = _stable_sort(results)
    assert sorted_results[0].score == 0.9
    assert sorted_results[1].chunk_id == "id-a"
    assert sorted_results[2].chunk_id == "id-z"


def test_stable_sort_deterministic():
    results = [
        SearchResult(f"id-{i}", i, "content", 0.5, "v1", "doc1")
        for i in range(10)
    ]
    r1 = _stable_sort(results[:])
    r2 = _stable_sort(results[:])
    assert [r.chunk_id for r in r1] == [r.chunk_id for r in r2]
