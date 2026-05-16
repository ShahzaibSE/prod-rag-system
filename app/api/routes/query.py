from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.query import ChunkResult, QueryRequest, QueryResponse
from app.core.logging import get_logger
from app.db.session import get_session
from app.embeddings.factory import create_embedding_provider
from app.embeddings.service import EmbeddingService
from app.retrieval.service import RetrievalService

router = APIRouter(prefix="/query", tags=["retrieval"])
logger = get_logger(__name__)


@router.post("", response_model=QueryResponse)
async def query_documents(
    request: QueryRequest,
    session: AsyncSession = Depends(get_session),
) -> QueryResponse:
    provider = create_embedding_provider()
    embedding_service = EmbeddingService(provider)
    retrieval_service = RetrievalService(session, embedding_service)

    results = await retrieval_service.retrieve(query=request.query, top_k=request.top_k)
    return QueryResponse(
        query=request.query,
        results=[
            ChunkResult(
                chunk_id=r.chunk_id,
                chunk_index=r.chunk_index,
                content=r.content,
                score=r.score,
                embedding_model_version=r.embedding_model_version,
                document_id=r.document_id,
            )
            for r in results
        ],
        total=len(results),
        model_version=embedding_service.model_version,
    )
