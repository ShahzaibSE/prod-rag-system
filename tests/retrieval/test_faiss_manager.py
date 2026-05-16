import pytest
import numpy as np
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock


@pytest.fixture
def temp_faiss_path(tmp_path):
    return tmp_path


def test_faiss_manager_creates_new_index(temp_faiss_path):
    with patch("app.core.config.settings") as mock_settings:
        mock_settings.faiss_index_path = temp_faiss_path
        mock_settings.faiss_persist_after_writes = False
        mock_settings.faiss_load_on_startup = False
        mock_settings.openai_embedding_dimension = 4

        from app.retrieval.faiss_manager import FAISSManager

        manager = FAISSManager("v1", 4)
        manager.load_or_create()
        assert manager.total_vectors == 0


def test_faiss_manager_add_and_search(temp_faiss_path):
    with patch("app.core.config.settings") as mock_settings:
        mock_settings.faiss_index_path = temp_faiss_path
        mock_settings.faiss_persist_after_writes = False
        mock_settings.faiss_load_on_startup = False
        mock_settings.openai_embedding_dimension = 4

        from app.retrieval.faiss_manager import FAISSManager

        manager = FAISSManager("v1", 4)
        manager.load_or_create()

        vectors = np.array([[1.0, 0.0, 0.0, 0.0]], dtype=np.float32)
        start_id = manager.add_vectors(vectors)
        assert start_id == 0
        assert manager.total_vectors == 1

        query = np.array([[1.0, 0.0, 0.0, 0.0]], dtype=np.float32)
        distances, indices = manager.search(query, top_k=1)
        assert indices[0][0] == 0


def test_faiss_manager_empty_search_returns_empty(temp_faiss_path):
    with patch("app.core.config.settings") as mock_settings:
        mock_settings.faiss_index_path = temp_faiss_path
        mock_settings.faiss_persist_after_writes = False
        mock_settings.faiss_load_on_startup = False
        mock_settings.openai_embedding_dimension = 4

        from app.retrieval.faiss_manager import FAISSManager

        manager = FAISSManager("v1", 4)
        manager.load_or_create()

        query = np.array([[1.0, 0.0, 0.0, 0.0]], dtype=np.float32)
        distances, indices = manager.search(query, top_k=5)
        assert indices.size == 0 or len(indices[0]) == 0


def test_faiss_manager_persist_and_reload(temp_faiss_path):
    with patch("app.core.config.settings") as mock_settings:
        mock_settings.faiss_index_path = temp_faiss_path
        mock_settings.faiss_persist_after_writes = True
        mock_settings.faiss_load_on_startup = False
        mock_settings.openai_embedding_dimension = 4

        from app.retrieval.faiss_manager import FAISSManager

        manager1 = FAISSManager("persist-test", 4)
        manager1.load_or_create()
        vectors = np.array([[1.0, 2.0, 3.0, 4.0]], dtype=np.float32)
        manager1.add_vectors(vectors)

        # Load from disk
        manager2 = FAISSManager("persist-test", 4)
        manager2.load_or_create()
        assert manager2.total_vectors == 1
