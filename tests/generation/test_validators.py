import pytest

from app.core.exceptions import HallucinatedCitationError
from app.generation.schemas import Citation, GenerationResponse
from app.generation.validators import validate_citations_match_chunks


def _make_response(chunk_ids: list[str]) -> GenerationResponse:
    citations = [
        Citation(chunk_id=cid, text_snippet="snippet", relevance_score=0.9)
        for cid in chunk_ids
    ]
    return GenerationResponse(
        answer="test answer",
        citations=citations,
        confidence=0.8,
        insufficient_context=False,
    )


def test_valid_citations_pass():
    response = _make_response(["chunk-1", "chunk-2"])
    validate_citations_match_chunks(response, {"chunk-1", "chunk-2", "chunk-3"})


def test_hallucinated_citation_raises():
    response = _make_response(["chunk-1", "fake-chunk-999"])
    with pytest.raises(HallucinatedCitationError) as exc_info:
        validate_citations_match_chunks(response, {"chunk-1", "chunk-2"})
    assert exc_info.value.cited_id == "fake-chunk-999"


def test_empty_citations_pass():
    response = _make_response([])
    validate_citations_match_chunks(response, {"chunk-1"})


def test_hallucinated_citation_error_has_valid_ids():
    response = _make_response(["hallucinated-id"])
    valid_ids = {"real-1", "real-2"}
    with pytest.raises(HallucinatedCitationError) as exc_info:
        validate_citations_match_chunks(response, valid_ids)
    assert exc_info.value.valid_ids == valid_ids
