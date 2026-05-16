import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

from app.generation.schemas import Citation, GenerationResponse
from app.retrieval.service import SearchResult


@pytest.fixture
def client(mock_redis):
    from main import create_app

    app = create_app()
    return TestClient(app, raise_server_exceptions=False)


def test_generate_returns_answer(client):
    mock_chunks = [SearchResult("chunk-1", 0, "AI content", 0.9, "v1", "doc-1")]
    mock_response = GenerationResponse(
        answer="AI is artificial intelligence.",
        citations=[Citation(chunk_id="chunk-1", text_snippet="AI content", relevance_score=0.9)],
        confidence=0.85,
        insufficient_context=False,
    )

    with (
        patch("app.api.routes.generate.RetrievalService") as MockRetrieval,
        patch("app.api.routes.generate.GenerationService") as MockGeneration,
        patch("app.api.routes.generate.EmbeddingService"),
        patch("app.api.routes.generate.create_embedding_provider"),
        patch("app.api.routes.generate.OpenAIGenerationProvider"),
    ):
        mock_retrieval = AsyncMock()
        mock_retrieval.retrieve.return_value = mock_chunks
        MockRetrieval.return_value = mock_retrieval

        mock_generation = AsyncMock()
        mock_generation.generate.return_value = mock_response
        MockGeneration.return_value = mock_generation

        response = client.post("/generate", json={"query": "What is AI?", "top_k": 5})
        assert response.status_code == 200
        data = response.json()
        assert data["answer"] == "AI is artificial intelligence."
        assert data["confidence"] == 0.85
        assert data["chunks_retrieved"] == 1


def test_generate_empty_query_returns_422(client):
    response = client.post("/generate", json={"query": ""})
    assert response.status_code == 422
