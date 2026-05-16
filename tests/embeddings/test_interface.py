import pytest
from unittest.mock import AsyncMock

from app.embeddings.interface import EmbeddingProvider


def test_embedding_provider_protocol_is_checkable():
    class MockProvider:
        model_name = "test-model"
        model_version = "v1"
        dimension = 1536

        async def embed_texts(self, texts: list[str]) -> list[list[float]]:
            return [[0.1] * 1536 for _ in texts]

        async def embed_query(self, query: str) -> list[float]:
            return [0.1] * 1536

    provider = MockProvider()
    assert isinstance(provider, EmbeddingProvider)


def test_non_conforming_class_is_not_provider():
    class BadProvider:
        pass

    assert not isinstance(BadProvider(), EmbeddingProvider)
