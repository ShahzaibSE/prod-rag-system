from dataclasses import dataclass


@dataclass(frozen=True)
class WorkerConfig:
    JOB_TIMEOUT_SECONDS: int = 300
    MAX_RETRY_ATTEMPTS: int = 3
    RETRY_BASE_DELAY_SECONDS: float = 1.0
    RETRY_MAX_DELAY_SECONDS: float = 60.0
    RETRY_EXPONENTIAL_BASE: float = 2.0


WORKER_CONFIG = WorkerConfig()
