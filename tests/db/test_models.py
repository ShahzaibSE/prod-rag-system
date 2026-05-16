import pytest
from uuid import uuid4

from app.db.models.document import Document
from app.db.models.chunk import Chunk
from app.db.models.ingestion_job import IngestionJob, JobStatus
from app.db.models.embedding_model import EmbeddingModelVersion


def test_document_model_instantiation():
    doc = Document(
        content_hash="abc123",
        filename="test.txt",
        mime_type="text/plain",
        total_chunks=0,
    )
    assert doc.content_hash == "abc123"
    assert doc.filename == "test.txt"
    assert doc.total_chunks == 0


def test_chunk_model_instantiation():
    doc_id = uuid4()
    chunk = Chunk(
        document_id=doc_id,
        chunk_index=0,
        content="Some chunk content",
        content_hash="deadbeef",
        embedding_model_version="v1",
    )
    assert chunk.chunk_index == 0
    assert chunk.embedding_model_version == "v1"
    assert chunk.faiss_index_id is None
    assert chunk.embedding_vector is None


def test_ingestion_job_default_status():
    job = IngestionJob(
        document_id=uuid4(),
        status=JobStatus.PENDING,
        retry_count=0,
    )
    assert job.status == JobStatus.PENDING
    # SQLAlchemy column defaults apply at INSERT time, not construction
    assert job.retry_count == 0
    assert job.error_message is None


def test_job_status_enum_values():
    assert JobStatus.PENDING.value == "PENDING"
    assert JobStatus.PROCESSING.value == "PROCESSING"
    assert JobStatus.COMPLETED.value == "COMPLETED"
    assert JobStatus.FAILED.value == "FAILED"


def test_embedding_model_version_instantiation():
    model = EmbeddingModelVersion(
        model_name="text-embedding-3-small",
        version="v1",
        dimension=1536,
        is_active=True,
    )
    assert model.model_name == "text-embedding-3-small"
    assert model.dimension == 1536
    assert model.is_active is True
