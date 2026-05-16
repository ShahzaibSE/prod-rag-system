import json
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.generation.schemas import Citation, GenerationResponse
from app.retrieval.service import SearchResult


def _make_chunks() -> list[SearchResult]:
    return [
        SearchResult("chunk-1", 0, "Relevant content about AI.", 0.9, "v1", "doc-1"),
        SearchResult("chunk-2", 1, "More information on machine learning.", 0.8, "v1", "doc-1"),
    ]


def _valid_json_response(chunk_ids: list[str]) -> str:
    return json.dumps(
        {
            "answer": "AI is a field of computer science.",
            "citations": [
                {"chunk_id": cid, "text_snippet": "Relevant content", "relevance_score": 0.9}
                for cid in chunk_ids
            ],
            "confidence": 0.85,
            "insufficient_context": False,
        }
    )


@pytest.mark.asyncio
async def test_generate_with_valid_response():
    from app.generation.service import GenerationService

    mock_provider = MagicMock()
    mock_provider.generate = AsyncMock(
        return_value=_valid_json_response(["chunk-1"])
    )

    service = GenerationService(mock_provider)
    chunks = _make_chunks()
    response = await service.generate("What is AI?", chunks)

    assert response.answer
    assert response.confidence == 0.85
    assert not response.insufficient_context


@pytest.mark.asyncio
async def test_generate_with_empty_chunks_returns_insufficient_context():
    from app.generation.service import GenerationService

    mock_provider = MagicMock()
    service = GenerationService(mock_provider)
    response = await service.generate("What is AI?", [])

    assert response.insufficient_context is True
    assert response.confidence == 0.0
    mock_provider.generate.assert_not_called()


@pytest.mark.asyncio
async def test_generate_hallucinated_citation_raises_or_fallbacks():
    from app.generation.service import GenerationService
    from app.core.exceptions import MalformedLLMOutputError

    mock_provider = MagicMock()
    mock_provider.generate = AsyncMock(
        return_value=_valid_json_response(["hallucinated-chunk-99"])
    )

    service = GenerationService(mock_provider)
    chunks = _make_chunks()

    with pytest.raises(MalformedLLMOutputError):
        await service.generate("What is AI?", chunks)


@pytest.mark.asyncio
async def test_generate_malformed_json_raises():
    from app.generation.service import GenerationService
    from app.core.exceptions import MalformedLLMOutputError

    mock_provider = MagicMock()
    mock_provider.generate = AsyncMock(return_value="not valid json at all {{{{")

    service = GenerationService(mock_provider)
    chunks = _make_chunks()

    with pytest.raises(MalformedLLMOutputError):
        await service.generate("What is AI?", chunks)
