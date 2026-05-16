from dataclasses import dataclass

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.query_cache import cache_query_result, get_cached_query_result
from app.core.config import settings
from app.core.exceptions import NoRelevantChunksError
from app.core.logging import get_logger
from app.db.models.chunk import Chunk
from app.db.repositories.chunk import ChunkRepository
from app.embeddings.service import EmbeddingService
from app.retrieval.faiss_manager import get_faiss_manager

logger = get_logger(__name__)


@dataclass
class SearchResult:
    chunk_id: str
    chunk_index: int
    content: str
    score: float
    embedding_model_version: str
    document_id: str


def _validate_top_k(requested: int) -> int:
    if requested < 1:
        raise ValueError("top_k must be >= 1")
    return min(requested, settings.retrieval_top_k_max)


def _apply_threshold(results: list[SearchResult], threshold: float) -> list[SearchResult]:
    return [r for r in results if r.score >= threshold]


def _stable_sort(results: list[SearchResult]) -> list[SearchResult]:
    # Primary: score DESC, Secondary: chunk_id ASC (deterministic tie-break)
    return sorted(results, key=lambda r: (-r.score, r.chunk_id))


class RetrievalService:
    def __init__(self, session: AsyncSession, embedding_service: EmbeddingService) -> None:
        self._session = session
        self._embedding_service = embedding_service

    async def retrieve(
        self,
        query: str,
        top_k: int | None = None,
    ) -> list[SearchResult]:
        top_k = _validate_top_k(top_k or settings.retrieval_top_k_default)
        model_version = self._embedding_service.model_version

        cached = await get_cached_query_result(query, model_version, top_k)
        if cached is not None:
            logger.debug("query_cache_hit", model_version=model_version)
            return [SearchResult(**r) for r in cached]

        query_embedding = await self._embedding_service.embed_query(query)
        query_vector = np.array([query_embedding], dtype=np.float32)

        faiss_manager = get_faiss_manager(model_version, self._embedding_service.dimension)
        distances, indices = faiss_manager.search(query_vector, top_k)

        faiss_ids = [int(i) for i in indices[0] if i >= 0]
        if not faiss_ids:
            logger.info("no_results_found", query=query[:100])
            return self._handle_empty(query)

        chunk_repo = ChunkRepository(self._session)
        all_chunks = await chunk_repo.get_by_embedding_version(model_version)
        faiss_id_to_chunk: dict[int, Chunk] = {
            c.faiss_index_id: c for c in all_chunks if c.faiss_index_id is not None
        }

        results: list[SearchResult] = []
        for faiss_id, dist in zip(faiss_ids, distances[0]):
            chunk = faiss_id_to_chunk.get(faiss_id)
            if chunk:
                # Convert L2 distance to similarity score (0-1 range, higher is better)
                score = float(1.0 / (1.0 + dist))
                results.append(
                    SearchResult(
                        chunk_id=str(chunk.id),
                        chunk_index=chunk.chunk_index,
                        content=chunk.content,
                        score=score,
                        embedding_model_version=chunk.embedding_model_version,
                        document_id=str(chunk.document_id),
                    )
                )

        results = _apply_threshold(results, settings.retrieval_similarity_threshold)
        results = _stable_sort(results)

        serializable = [
            {
                "chunk_id": r.chunk_id,
                "chunk_index": r.chunk_index,
                "content": r.content,
                "score": r.score,
                "embedding_model_version": r.embedding_model_version,
                "document_id": r.document_id,
            }
            for r in results
        ]
        await cache_query_result(query, model_version, top_k, serializable)
        logger.info("retrieval_completed", results=len(results), model_version=model_version)
        return results

    def _handle_empty(self, query: str) -> list[SearchResult]:
        if settings.retrieval_empty_result_behavior == "raise_error":
            raise NoRelevantChunksError(
                query=query, threshold=settings.retrieval_similarity_threshold
            )
        return []
