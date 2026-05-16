from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FAISSConfig:
    index_path: Path = Path("faiss_indexes")
    load_on_startup: bool = True
    persist_after_writes: bool = True
    index_type: str = "Flat"


@dataclass(frozen=True)
class RetrievalConfig:
    top_k_default: int = 5
    top_k_max: int = 50
    similarity_threshold: float = 0.0
    empty_result_behavior: str = "return_empty"


FAISS_CONFIG = FAISSConfig()
RETRIEVAL_CONFIG = RetrievalConfig()
