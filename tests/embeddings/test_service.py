import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.fixture
def mock_provider():
    provider = MagicMock()
    provider.model_name = "test-model"
    provider.model_version = "v1"
    provider.dimension = 1536
    provider.embed_texts = AsyncMock(return_value=[[0.1] * 1536])
    provider.embed_query = AsyncMock(return_value=[0.1] * 1536)
    return provider


@pytest.mark.asyncio
async def test_embed_text_cache_miss(mock_provider, mock_redis):
    mock_redis.get.return_value = None

    from app.embeddings.service import EmbeddingService

    service = EmbeddingService(mock_provider)
    result = await service.embed_text("hello world")

    assert len(result) == 1536
    mock_provider.embed_texts.assert_called_once()
    mock_redis.setex.assert_called_once()


@pytest.mark.asyncio
async def test_embed_text_cache_hit(mock_provider, mock_redis):
    import struct

    cached = struct.pack("1536f", *([0.5] * 1536))
    mock_redis.get.return_value = cached

    from app.embeddings.service import EmbeddingService

    service = EmbeddingService(mock_provider)
    result = await service.embed_text("cached text")

    assert len(result) == 1536
    mock_provider.embed_texts.assert_not_called()


def test_serialize_deserialize_roundtrip():
    from app.embeddings.service import EmbeddingService

    original = [0.1, 0.2, 0.3, 0.4, 0.5]
    serialized = EmbeddingService.serialize_embedding(original)
    deserialized = EmbeddingService.deserialize_embedding(serialized)

    assert len(deserialized) == len(original)
    for a, b in zip(original, deserialized):
        assert abs(a - b) < 1e-5


def test_model_version_property(mock_provider):
    from app.embeddings.service import EmbeddingService

    service = EmbeddingService(mock_provider)
    assert service.model_version == "v1"


def test_dimension_property(mock_provider):
    from app.embeddings.service import EmbeddingService

    service = EmbeddingService(mock_provider)
    assert service.dimension == 1536
