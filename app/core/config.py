from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "rag_db"
    postgres_user: str = "rag_user"
    postgres_password: str = "rag_password"

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str | None = None

    # OpenAI
    openai_api_key: str = ""
    openai_embedding_model: str = "text-embedding-3-small"
    openai_embedding_version: str = "v1"
    openai_embedding_dimension: int = 1536
    openai_generation_model: str = "gpt-4o-mini"

    # FAISS
    faiss_index_path: Path = Path("faiss_indexes")
    faiss_load_on_startup: bool = True
    faiss_persist_after_writes: bool = True

    # Retrieval
    retrieval_top_k_default: int = 5
    retrieval_top_k_max: int = 50
    retrieval_similarity_threshold: float = 0.0
    retrieval_empty_result_behavior: str = "return_empty"

    # Generation
    generation_temperature: float = 0.0
    generation_top_p: float = 1.0
    generation_seed: int | None = 42
    generation_max_input_tokens: int = 4000
    generation_max_output_tokens: int = 1000
    generation_strict_schema_validation: bool = True
    generation_reject_malformed_output: bool = True
    generation_max_retries: int = 2

    # Logging
    log_level: str = "INFO"
    log_format: str = "json"

    @property
    def postgres_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


settings = Settings()
