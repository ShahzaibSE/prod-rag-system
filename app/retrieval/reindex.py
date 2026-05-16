import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.client import get_redis
from app.cache.keys import reindex_lock_key
from app.cache.query_cache import invalidate_query_cache_for_version
from app.core.logging import get_logger
from app.db.repositories.chunk import ChunkRepository
from app.embeddings.service import EmbeddingService

logger = get_logger(__name__)

REINDEX_LOCK_TTL = 3600  # 1 hour max lock


async def acquire_reindex_lock(version: str) -> bool:
    redis = get_redis()
    result = await redis.set(reindex_lock_key(version), "1", nx=True, ex=REINDEX_LOCK_TTL)
    return result is not None


async def release_reindex_lock(version: str) -> None:
    redis = get_redis()
    await redis.delete(reindex_lock_key(version))


async def reindex_version(session: AsyncSession, model_version: str) -> int:
    if not await acquire_reindex_lock(model_version):
        logger.warning("reindex_already_running", model_version=model_version)
        return 0

    try:
        chunk_repo = ChunkRepository(session)
        chunks = await chunk_repo.get_by_embedding_version(model_version)
        logger.info("reindex_started", model_version=model_version, chunk_count=len(chunks))

        embeddings: list[tuple[int, np.ndarray]] = []
        for chunk in chunks:
            if chunk.embedding_vector and chunk.faiss_index_id is not None:
                vector = np.array(
                    EmbeddingService.deserialize_embedding(chunk.embedding_vector), dtype=np.float32
                )
                embeddings.append((chunk.faiss_index_id, vector))

        from app.retrieval.faiss_manager import get_faiss_manager

        faiss_manager = get_faiss_manager(model_version)
        faiss_manager.rebuild_from_embeddings(embeddings)
        await invalidate_query_cache_for_version(model_version)

        logger.info("reindex_completed", model_version=model_version, indexed=len(embeddings))
        return len(embeddings)
    except Exception as exc:
        logger.error("reindex_failed", model_version=model_version, error=str(exc))
        raise
    finally:
        await release_reindex_lock(model_version)
