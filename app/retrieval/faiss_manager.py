import threading
from pathlib import Path

import faiss
import numpy as np

from app.core.logging import get_logger

logger = get_logger(__name__)

_managers: dict[str, "FAISSManager"] = {}
_managers_lock = threading.Lock()


class FAISSManager:
    def __init__(self, model_version: str, dimension: int) -> None:
        self.model_version = model_version
        self.dimension = dimension
        self._index: faiss.IndexIDMap | None = None
        self._write_lock = threading.Lock()
        self._next_id = 0

    def _get_index_path(self) -> Path:
        from app.core.config import settings

        path = settings.faiss_index_path / self.model_version
        path.mkdir(parents=True, exist_ok=True)
        return path / "index.faiss"

    def load_or_create(self) -> None:
        index_path = self._get_index_path()
        if index_path.exists():
            try:
                self._index = faiss.read_index(str(index_path))
                self._next_id = self._index.ntotal
                logger.info(
                    "faiss_index_loaded",
                    path=str(index_path),
                    ntotal=self._index.ntotal,
                    model_version=self.model_version,
                )
            except Exception as exc:
                logger.error(
                    "faiss_index_corrupted",
                    path=str(index_path),
                    error=str(exc),
                    model_version=self.model_version,
                )
                self._rebuild_from_db()
        else:
            self._create_new_index()

    def _create_new_index(self) -> None:
        self._index = faiss.IndexIDMap(faiss.IndexFlatL2(self.dimension))
        self._next_id = 0
        logger.info("faiss_index_created", dimension=self.dimension, model_version=self.model_version)

    def _rebuild_from_db(self) -> None:
        logger.warning(
            "faiss_index_rebuild_triggered",
            model_version=self.model_version,
        )
        self._create_new_index()

    def add_vectors(self, vectors: np.ndarray) -> int:
        with self._write_lock:
            if self._index is None:
                self.load_or_create()
            start_id = self._next_id
            ids = np.arange(start_id, start_id + len(vectors), dtype=np.int64)
            self._index.add_with_ids(vectors, ids)  # type: ignore[union-attr]
            self._next_id += len(vectors)
            from app.core.config import settings

            if settings.faiss_persist_after_writes:
                self._persist()
            return start_id

    def search(self, query_vector: np.ndarray, top_k: int) -> tuple[np.ndarray, np.ndarray]:
        if self._index is None:
            self.load_or_create()
        if self._index.ntotal == 0:  # type: ignore[union-attr]
            return np.array([[]], dtype=np.float32), np.array([[]], dtype=np.int64)
        k = min(top_k, self._index.ntotal)  # type: ignore[union-attr]
        distances, indices = self._index.search(query_vector, k)  # type: ignore[union-attr]
        return distances, indices

    def _persist(self) -> None:
        index_path = self._get_index_path()
        tmp_path = index_path.with_suffix(".tmp")
        faiss.write_index(self._index, str(tmp_path))  # type: ignore[arg-type]
        tmp_path.rename(index_path)
        logger.debug("faiss_index_persisted", path=str(index_path))

    def rebuild_from_embeddings(self, embeddings: list[tuple[int, np.ndarray]]) -> None:
        with self._write_lock:
            self._create_new_index()
            if embeddings:
                vectors = np.array([e[1] for e in embeddings], dtype=np.float32)
                ids = np.array([e[0] for e in embeddings], dtype=np.int64)
                self._index.add_with_ids(vectors, ids)  # type: ignore[union-attr]
            self._next_id = self._index.ntotal  # type: ignore[union-attr]
            self._persist()
            logger.info(
                "faiss_index_rebuilt",
                ntotal=self._index.ntotal,  # type: ignore[union-attr]
                model_version=self.model_version,
            )

    @property
    def total_vectors(self) -> int:
        if self._index is None:
            return 0
        return self._index.ntotal


def get_faiss_manager(model_version: str, dimension: int | None = None) -> FAISSManager:
    with _managers_lock:
        if model_version not in _managers:
            if dimension is None:
                from app.core.config import settings

                dimension = settings.openai_embedding_dimension
            manager = FAISSManager(model_version, dimension)
            from app.core.config import settings

            if settings.faiss_load_on_startup:
                manager.load_or_create()
            _managers[model_version] = manager
        return _managers[model_version]
