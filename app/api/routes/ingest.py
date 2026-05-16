from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.ingest import IngestResponse
from app.core.logging import get_logger
from app.db.session import get_session
from app.ingestion.service import IngestionService

router = APIRouter(prefix="/ingest", tags=["ingestion"])
logger = get_logger(__name__)


@router.post("", response_model=IngestResponse)
async def ingest_document(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
) -> IngestResponse:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")

    service = IngestionService(session)
    result = await service.ingest_document(
        content=content,
        filename=file.filename or "unnamed",
        mime_type=file.content_type or "text/plain",
    )
    status = "accepted" if not result["duplicate"] else "duplicate"
    message = (
        "Document accepted for ingestion"
        if not result["duplicate"]
        else "Document already ingested"
    )
    return IngestResponse(
        job_id=result["job_id"],
        status=status,
        duplicate=result["duplicate"],
        message=message,
    )
