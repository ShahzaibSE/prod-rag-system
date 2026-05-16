from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.idempotency import check_and_set_idempotency, get_idempotency
from app.core.logging import get_correlation_id, get_logger
from app.core.utils import generate_correlation_id, sha256_hash
from app.db.models.ingestion_job import JobStatus
from app.db.repositories.document import DocumentRepository
from app.db.repositories.ingestion_job import IngestionJobRepository
from app.workers.queue import enqueue_ingestion_job

logger = get_logger(__name__)


class IngestionService:
    def __init__(self, session: AsyncSession) -> None:
        self._doc_repo = DocumentRepository(session)
        self._job_repo = IngestionJobRepository(session)
        self._session = session

    async def ingest_document(
        self,
        content: bytes,
        filename: str,
        mime_type: str = "text/plain",
    ) -> dict:
        content_hash = sha256_hash(content)
        correlation_id = get_correlation_id() or generate_correlation_id()

        # Check Redis idempotency cache first
        existing_job_id = await get_idempotency(content_hash)
        if existing_job_id and existing_job_id != "pending":
            logger.info(
                "duplicate_document_detected",
                content_hash=content_hash,
                existing_job_id=existing_job_id,
            )
            return {"job_id": existing_job_id, "duplicate": True}

        # Check DB for existing document
        existing_doc = await self._doc_repo.get_by_content_hash(content_hash)
        if existing_doc:
            jobs = await self._job_repo.get_by_document_id(existing_doc.id)
            if jobs:
                return {"job_id": str(jobs[0].id), "duplicate": True}

        document = await self._doc_repo.create(
            content_hash=content_hash,
            filename=filename,
            mime_type=mime_type,
        )
        job = await self._job_repo.create(
            document_id=document.id,
            status=JobStatus.PENDING,
            correlation_id=correlation_id,
        )
        await self._session.commit()

        # Set idempotency after commit so job_id is stable
        await check_and_set_idempotency(content_hash, str(job.id))
        await enqueue_ingestion_job(str(job.id), content.decode("utf-8", errors="replace"), str(document.id))

        logger.info(
            "ingestion_job_created",
            job_id=str(job.id),
            document_id=str(document.id),
            filename=filename,
        )
        return {"job_id": str(job.id), "duplicate": False}
