from app.core.exceptions import HallucinatedCitationError
from app.generation.schemas import GenerationResponse


def validate_citations_match_chunks(
    response: GenerationResponse,
    retrieved_chunk_ids: set[str],
) -> None:
    for citation in response.citations:
        if citation.chunk_id not in retrieved_chunk_ids:
            raise HallucinatedCitationError(
                cited_id=citation.chunk_id,
                valid_ids=retrieved_chunk_ids,
            )
