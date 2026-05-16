from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)


class ChunkResult(BaseModel):
    chunk_id: str
    chunk_index: int
    content: str
    score: float
    embedding_model_version: str
    document_id: str


class QueryResponse(BaseModel):
    query: str
    results: list[ChunkResult]
    total: int
    model_version: str
