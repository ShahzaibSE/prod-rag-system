import asyncio

from openai import AsyncOpenAI, RateLimitError

from app.core.config import settings
from app.core.exceptions import TransientEmbeddingError
from app.core.logging import get_logger

logger = get_logger(__name__)

BATCH_SIZE = 100
MAX_RETRIES = 3
RETRY_BASE_DELAY = 1.0


class OpenAIEmbeddingProvider:
    def __init__(self) -> None:
        self.model_name = settings.openai_embedding_model
        self.model_version = settings.openai_embedding_version
        self.dimension = settings.openai_embedding_dimension
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float]] = []
        for i in range(0, len(texts), BATCH_SIZE):
            batch = texts[i : i + BATCH_SIZE]
            embeddings = await self._embed_batch_with_retry(batch)
            results.extend(embeddings)
        return results

    async def embed_query(self, query: str) -> list[float]:
        results = await self.embed_texts([query])
        return results[0]

    async def _embed_batch_with_retry(self, texts: list[str]) -> list[list[float]]:
        for attempt in range(MAX_RETRIES):
            try:
                response = await self._client.embeddings.create(
                    model=self.model_name,
                    input=texts,
                )
                return [item.embedding for item in response.data]
            except RateLimitError as exc:
                delay = RETRY_BASE_DELAY * (2**attempt)
                logger.warning(
                    "embedding_rate_limited",
                    attempt=attempt,
                    delay=delay,
                    error=str(exc),
                )
                if attempt == MAX_RETRIES - 1:
                    raise TransientEmbeddingError(
                        f"Rate limited after {MAX_RETRIES} attempts: {exc}",
                        error_type="rate_limited",
                    ) from exc
                await asyncio.sleep(delay)
            except Exception as exc:
                raise TransientEmbeddingError(
                    f"Embedding API error: {exc}",
                    error_type="api_error",
                ) from exc
        return []
