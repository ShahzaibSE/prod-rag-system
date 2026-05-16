import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

from app.retrieval.service import SearchResult


@pytest.fixture
def client(mock_redis):
    from main import create_app

    app = create_app()
    return TestClient(app, raise_server_exceptions=False)


def test_query_returns_results(client):
    mock_results = [
        SearchResult("chunk-1", 0, "AI content", 0.9, "v1", "doc-1"),
    ]

    with (
        patch("app.api.routes.query.RetrievalService") as MockRetrieval,
        patch("app.api.routes.query.EmbeddingService") as MockEmbeddingService,
        patch("app.api.routes.query.create_embedding_provider"),
    ):
        mock_retrieval = AsyncMock()
        mock_retrieval.retrieve.return_value = mock_results
        MockRetrieval.return_value = mock_retrieval
        MockEmbeddingService.return_value.model_version = "v1"

        response = client.post("/query", json={"query": "What is AI?", "top_k": 5})
        assert response.status_code == 200
        data = response.json()
        assert "results" in data
        assert data["query"] == "What is AI?"


def test_query_empty_string_returns_422(client):
    response = client.post("/query", json={"query": "", "top_k": 5})
    assert response.status_code == 422


def test_query_top_k_exceeds_limit_returns_422(client):
    response = client.post("/query", json={"query": "test", "top_k": 100})
    assert response.status_code == 422
