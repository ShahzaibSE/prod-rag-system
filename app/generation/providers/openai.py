from openai import AsyncOpenAI

from app.core.config import settings
from app.core.exceptions import GenerationError, TransientError
from app.core.logging import get_logger
from app.generation.config import GENERATION_CONFIG

logger = get_logger(__name__)


class OpenAIGenerationProvider:
    def __init__(self) -> None:
        self.model_name = settings.openai_generation_model
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)

    async def generate(self, prompt: list[dict], max_tokens: int = 1000) -> str:
        kwargs: dict = {
            "model": self.model_name,
            "messages": prompt,
            "temperature": GENERATION_CONFIG.temperature,
            "top_p": GENERATION_CONFIG.top_p,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        if GENERATION_CONFIG.seed is not None:
            kwargs["seed"] = GENERATION_CONFIG.seed

        try:
            response = await self._client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content
            if not content:
                raise GenerationError("Empty response from LLM", error_type="empty_response")
            return content
        except GenerationError:
            raise
        except Exception as exc:
            logger.error("llm_generation_failed", error=str(exc), model=self.model_name)
            raise TransientError(f"LLM API error: {exc}", error_type="api_error") from exc
