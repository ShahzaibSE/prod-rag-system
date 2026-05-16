import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
import io


@pytest.fixture
def client(mock_redis):
    from main import create_app

    app = create_app()
    return TestClient(app, raise_server_exceptions=False)


def test_ingest_empty_file_returns_400(client):
    response = client.post(
        "/ingest",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert response.status_code == 400


def test_ingest_valid_file_returns_job_id(client):
    with (
        patch("app.api.routes.ingest.IngestionService") as MockService,
    ):
        mock_service = AsyncMock()
        mock_service.ingest_document.return_value = {"job_id": "test-job-1", "duplicate": False}
        MockService.return_value = mock_service

        response = client.post(
            "/ingest",
            files={"file": ("test.txt", b"some content here", "text/plain")},
        )
        assert response.status_code == 200
        data = response.json()
        assert "job_id" in data
        assert data["status"] == "accepted"


def test_ingest_duplicate_returns_duplicate_status(client):
    with patch("app.api.routes.ingest.IngestionService") as MockService:
        mock_service = AsyncMock()
        mock_service.ingest_document.return_value = {
            "job_id": "existing-job",
            "duplicate": True,
        }
        MockService.return_value = mock_service

        response = client.post(
            "/ingest",
            files={"file": ("dup.txt", b"duplicate content", "text/plain")},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["duplicate"] is True
        assert data["status"] == "duplicate"
