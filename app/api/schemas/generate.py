from pydantic import BaseModel, Field

from app.generation.schemas import Citation


class GenerateRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)


class GenerateResponse(BaseModel):
    query: str
    answer: str
    citations: list[Citation]
    confidence: float
    insufficient_context: bool
    chunks_retrieved: int
