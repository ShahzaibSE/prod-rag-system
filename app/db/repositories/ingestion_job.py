from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import now_utc
from app.db.models.ingestion_job import IngestionJob, JobStatus
from app.db.repositories.base import BaseRepository


class IngestionJobRepository(BaseRepository[IngestionJob]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(IngestionJob, session)

    async def get_by_document_id(self, document_id: UUID) -> list[IngestionJob]:
        result = await self.session.execute(
            select(IngestionJob)
            .where(IngestionJob.document_id == document_id)
            .order_by(IngestionJob.created_at.desc())
        )
        return list(result.scalars().all())

    async def update_status(
        self,
        job: IngestionJob,
        status: JobStatus,
        error_message: str | None = None,
        error_type: str | None = None,
    ) -> IngestionJob:
        job.status = status
        job.error_message = error_message
        job.error_type = error_type
        if status in (JobStatus.COMPLETED, JobStatus.FAILED):
            job.completed_at = now_utc()
        await self.session.flush()
        return job

    async def increment_retry_count(self, job: IngestionJob) -> IngestionJob:
        job.retry_count += 1
        await self.session.flush()
        return job
