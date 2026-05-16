from pydantic import BaseModel, Field


class Citation(BaseModel):
    chunk_id: str
    text_snippet: str
    relevance_score: float = Field(ge=0.0, le=1.0)


class GenerationResponse(BaseModel):
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    insufficient_context: bool = False
