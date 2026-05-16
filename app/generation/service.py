from pydantic import ValidationError

from app.core.exceptions import HallucinatedCitationError, MalformedLLMOutputError
from app.core.logging import get_logger
from app.generation.config import GENERATION_CONFIG
from app.generation.interface import LLMProvider
from app.generation.prompts import build_context_prompt
from app.generation.schemas import GenerationResponse
from app.generation.validators import validate_citations_match_chunks
from app.retrieval.service import SearchResult

logger = get_logger(__name__)


class GenerationService:
    def __init__(self, provider: LLMProvider) -> None:
        self._provider = provider

    async def generate(
        self,
        query: str,
        chunks: list[SearchResult],
    ) -> GenerationResponse:
        if not chunks:
            return GenerationResponse(
                answer="Insufficient context to answer the question.",
                citations=[],
                confidence=0.0,
                insufficient_context=True,
            )

        retrieved_ids = {c.chunk_id for c in chunks}
        prompt = build_context_prompt(query, chunks)
        last_error: Exception | None = None
        raw_response = ""

        for attempt in range(GENERATION_CONFIG.max_generation_retries + 1):
            try:
                raw_response = await self._provider.generate(
                    prompt, max_tokens=GENERATION_CONFIG.max_output_tokens
                )
                response = GenerationResponse.model_validate_json(raw_response)
                validate_citations_match_chunks(response, retrieved_ids)
                logger.info(
                    "generation_completed",
                    confidence=response.confidence,
                    citations=len(response.citations),
                    attempt=attempt,
                )
                return response
            except (ValidationError, HallucinatedCitationError) as exc:
                last_error = exc
                logger.warning(
                    "generation_validation_failed",
                    attempt=attempt,
                    error=str(exc),
                )
                if attempt < GENERATION_CONFIG.max_generation_retries:
                    continue

                if GENERATION_CONFIG.reject_malformed_output:
                    raise MalformedLLMOutputError(
                        raw_output=raw_response,
                        validation_error=str(exc),
                    )
                return GenerationResponse(
                    answer="Unable to generate valid response.",
                    citations=[],
                    confidence=0.0,
                    insufficient_context=True,
                )

        raise MalformedLLMOutputError(
            raw_output=raw_response,
            validation_error=str(last_error),
        )
