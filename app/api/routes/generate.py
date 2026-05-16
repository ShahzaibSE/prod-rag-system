from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.generate import GenerateRequest, GenerateResponse
from app.core.logging import get_logger
from app.db.session import get_session
from app.embeddings.factory import create_embedding_provider
from app.embeddings.service import EmbeddingService
from app.generation.providers.openai import OpenAIGenerationProvider
from app.generation.service import GenerationService
from app.retrieval.service import RetrievalService

router = APIRouter(prefix="/generate", tags=["generation"])
logger = get_logger(__name__)


@router.post("", response_model=GenerateResponse)
async def generate_answer(
    request: GenerateRequest,
    session: AsyncSession = Depends(get_session),
) -> GenerateResponse:
    embedding_provider = create_embedding_provider()
    embedding_service = EmbeddingService(embedding_provider)
    retrieval_service = RetrievalService(session, embedding_service)

    chunks = await retrieval_service.retrieve(query=request.query, top_k=request.top_k)

    generation_provider = OpenAIGenerationProvider()
    generation_service = GenerationService(generation_provider)
    response = await generation_service.generate(query=request.query, chunks=chunks)

    return GenerateResponse(
        query=request.query,
        answer=response.answer,
        citations=response.citations,
        confidence=response.confidence,
        insufficient_context=response.insufficient_context,
        chunks_retrieved=len(chunks),
    )
