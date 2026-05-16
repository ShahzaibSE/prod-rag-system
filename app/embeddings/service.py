import struct

from app.cache.embedding_cache import cache_embedding, get_cached_embedding
from app.core.logging import get_logger
from app.core.utils import sha256_hash
from app.embeddings.interface import EmbeddingProvider

logger = get_logger(__name__)


class EmbeddingService:
    def __init__(self, provider: EmbeddingProvider) -> None:
        self._provider = provider

    @property
    def model_version(self) -> str:
        return self._provider.model_version

    @property
    def model_name(self) -> str:
        return self._provider.model_name

    @property
    def dimension(self) -> int:
        return self._provider.dimension

    async def embed_text(self, text: str) -> list[float]:
        content_hash = sha256_hash(text)
        cached = await get_cached_embedding(content_hash, self._provider.model_version)
        if cached is not None:
            logger.debug("embedding_cache_hit", model_version=self._provider.model_version)
            return cached
        logger.info("embedding_cache_miss", model_version=self._provider.model_version)
        embeddings = await self._provider.embed_texts([text])
        embedding = embeddings[0]
        await cache_embedding(content_hash, self._provider.model_version, embedding)
        return embedding

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float] | None] = [None] * len(texts)
        uncached_indices: list[int] = []
        uncached_texts: list[str] = []

        for i, text in enumerate(texts):
            content_hash = sha256_hash(text)
            cached = await get_cached_embedding(content_hash, self._provider.model_version)
            if cached is not None:
                results[i] = cached
            else:
                uncached_indices.append(i)
                uncached_texts.append(text)

        if uncached_texts:
            new_embeddings = await self._provider.embed_texts(uncached_texts)
            for idx, text, embedding in zip(uncached_indices, uncached_texts, new_embeddings):
                content_hash = sha256_hash(text)
                await cache_embedding(content_hash, self._provider.model_version, embedding)
                results[idx] = embedding

        logger.info(
            "embeddings_computed",
            total=len(texts),
            cached=len(texts) - len(uncached_texts),
            api_calls=len(uncached_texts),
            model_version=self._provider.model_version,
        )
        return [r for r in results if r is not None]

    async def embed_query(self, query: str) -> list[float]:
        return await self.embed_text(query)

    @staticmethod
    def serialize_embedding(embedding: list[float]) -> bytes:
        return struct.pack(f"{len(embedding)}f", *embedding)

    @staticmethod
    def deserialize_embedding(data: bytes) -> list[float]:
        count = len(data) // 4
        return list(struct.unpack(f"{count}f", data))
