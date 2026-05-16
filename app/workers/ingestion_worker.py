import asyncio
import random
import time

from app.core.logging import get_logger, set_correlation_id
from app.db.models.ingestion_job import JobStatus
from app.db.repositories.chunk import ChunkRepository
from app.db.repositories.document import DocumentRepository
from app.db.repositories.ingestion_job import IngestionJobRepository
from app.db.session import async_session_factory
from app.embeddings.factory import create_embedding_provider
from app.embeddings.service import EmbeddingService
from app.ingestion.chunker import chunk_text
from app.workers.config import WORKER_CONFIG
from app.workers.failure_classifier import classify_error
from app.workers.queue import acquire_job_lease, dequeue_ingestion_job, release_job_lease

logger = get_logger(__name__)


async def _retry_delay(attempt: int) -> None:
    jitter = random.uniform(0, 1)
    delay = min(
        WORKER_CONFIG.RETRY_BASE_DELAY_SECONDS * (WORKER_CONFIG.RETRY_EXPONENTIAL_BASE**attempt)
        + jitter,
        WORKER_CONFIG.RETRY_MAX_DELAY_SECONDS,
    )
    await asyncio.sleep(delay)


async def process_ingestion_job(job_id: str, content: str, document_id: str) -> None:
    if not await acquire_job_lease(job_id):
        logger.warning("job_lease_already_held", job_id=job_id)
        return

    async with async_session_factory() as session:
        job_repo = IngestionJobRepository(session)
        doc_repo = DocumentRepository(session)
        chunk_repo = ChunkRepository(session)

        job = await job_repo.get_by_id(job_id)
        if job is None:
            logger.error("job_not_found", job_id=job_id)
            await release_job_lease(job_id)
            return

        if job.correlation_id:
            set_correlation_id(job.correlation_id)

        start_time = time.monotonic()

        try:
            await job_repo.update_status(job, JobStatus.PROCESSING)
            await session.commit()

            embedding_provider = create_embedding_provider()
            embedding_service = EmbeddingService(embedding_provider)

            chunks = chunk_text(content)

            doc = await doc_repo.get_by_id(document_id)
            if doc:
                await doc_repo.update_total_chunks(doc, len(chunks))

            for i, chunk in enumerate(chunks):
                # Cooperative timeout checkpoint
                elapsed = time.monotonic() - start_time
                if elapsed > WORKER_CONFIG.JOB_TIMEOUT_SECONDS:
                    logger.warning("job_timeout_checkpoint", job_id=job_id, chunk_index=i)
                    raise TimeoutError(f"Job timed out after {elapsed:.1f}s at chunk {i}")

                embedding = await embedding_service.embed_text(chunk.content)
                serialized = EmbeddingService.serialize_embedding(embedding)

                chunk_record = await chunk_repo.create(
                    document_id=document_id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    content_hash=chunk.content_hash,
                    embedding_model_version=embedding_service.model_version,
                    embedding_vector=serialized,
                )

                try:
                    from app.retrieval.faiss_manager import get_faiss_manager

                    import numpy as np

                    faiss_manager = get_faiss_manager(
                        embedding_service.model_version, embedding_service.dimension
                    )
                    vector = np.array([embedding], dtype=np.float32)
                    faiss_index_id = faiss_manager.add_vectors(vector)
                    await chunk_repo.update_embedding(chunk_record, faiss_index_id, serialized)
                except Exception as faiss_exc:
                    logger.warning("faiss_add_failed", error=str(faiss_exc), chunk_index=i)

            await session.commit()
            await job_repo.update_status(job, JobStatus.COMPLETED)
            await session.commit()
            logger.info("job_completed", job_id=job_id, chunks=len(chunks))

        except Exception as exc:
            error_category = classify_error(exc)
            logger.error(
                "job_failed",
                job_id=job_id,
                error=str(exc),
                error_category=error_category,
                retry_count=job.retry_count,
                exc_info=True,
            )
            await session.rollback()

            async with async_session_factory() as error_session:
                error_job_repo = IngestionJobRepository(error_session)
                error_job = await error_job_repo.get_by_id(job_id)
                if error_job:
                    if (
                        error_category == "transient"
                        and error_job.retry_count < WORKER_CONFIG.MAX_RETRY_ATTEMPTS
                    ):
                        await error_job_repo.increment_retry_count(error_job)
                        await error_job_repo.update_status(error_job, JobStatus.PENDING)
                        await error_session.commit()
                        await _retry_delay(error_job.retry_count)
                        from app.workers.queue import enqueue_ingestion_job

                        await enqueue_ingestion_job(job_id, content, document_id)
                    else:
                        await error_job_repo.update_status(
                            error_job,
                            JobStatus.FAILED,
                            error_message=str(exc),
                            error_type=type(exc).__name__,
                        )
                        await error_session.commit()
        finally:
            await release_job_lease(job_id)


async def run_worker() -> None:
    logger.info("worker_started")
    while True:
        job_data = await dequeue_ingestion_job(timeout=5)
        if job_data:
            await process_ingestion_job(
                job_data["job_id"],
                job_data["content"],
                job_data["document_id"],
            )
