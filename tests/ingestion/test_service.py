import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_ingest_document_creates_job(mock_redis):
    from unittest.mock import AsyncMock, MagicMock, patch

    mock_session = AsyncMock()
    mock_doc = MagicMock()
    mock_doc.id = "doc-uuid-1"
    mock_job = MagicMock()
    mock_job.id = "job-uuid-1"

    with (
        patch("app.ingestion.service.DocumentRepository") as MockDocRepo,
        patch("app.ingestion.service.IngestionJobRepository") as MockJobRepo,
        patch("app.ingestion.service.enqueue_ingestion_job", new_callable=AsyncMock),
    ):
        mock_doc_repo = AsyncMock()
        mock_doc_repo.get_by_content_hash.return_value = None
        mock_doc_repo.create.return_value = mock_doc
        MockDocRepo.return_value = mock_doc_repo

        mock_job_repo = AsyncMock()
        mock_job_repo.create.return_value = mock_job
        MockJobRepo.return_value = mock_job_repo

        mock_session.commit = AsyncMock()

        from app.ingestion.service import IngestionService

        service = IngestionService(mock_session)
        result = await service.ingest_document(b"test content", "test.txt")

        assert result["duplicate"] is False
        assert "job_id" in result


@pytest.mark.asyncio
async def test_ingest_duplicate_document(mock_redis):
    mock_redis.get.return_value = b"existing-job-id"

    from unittest.mock import AsyncMock, MagicMock, patch

    mock_session = AsyncMock()

    with patch("app.ingestion.service.DocumentRepository") as MockDocRepo:
        mock_doc_repo = AsyncMock()
        MockDocRepo.return_value = mock_doc_repo

        from app.ingestion.service import IngestionService

        service = IngestionService(mock_session)
        result = await service.ingest_document(b"duplicate content", "dup.txt")

        assert result["duplicate"] is True
        assert result["job_id"] == "existing-job-id"
