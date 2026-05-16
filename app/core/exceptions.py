class RAGBaseException(Exception):
    """Root exception for all RAG system errors."""

    def __init__(self, message: str, *, error_type: str = "unknown") -> None:
        super().__init__(message)
        self.message = message
        self.error_type = error_type


class TransientError(RAGBaseException):
    """Error that may resolve on retry."""


class FatalError(RAGBaseException):
    """Error that will not resolve on retry."""


class IngestionError(RAGBaseException):
    """Error during document ingestion."""


class TransientIngestionError(TransientError, IngestionError):
    pass


class FatalIngestionError(FatalError, IngestionError):
    pass


class RetrievalError(RAGBaseException):
    """Error during vector retrieval."""


class GenerationError(RAGBaseException):
    """Error during LLM generation."""


class EmbeddingError(RAGBaseException):
    """Error during embedding computation."""


class TransientEmbeddingError(TransientError, EmbeddingError):
    pass


class NoRelevantChunksError(RetrievalError):
    def __init__(self, query: str, threshold: float) -> None:
        super().__init__(
            f"No relevant chunks found for query above threshold {threshold}",
            error_type="no_relevant_chunks",
        )
        self.query = query
        self.threshold = threshold


class HallucinatedCitationError(GenerationError):
    def __init__(self, cited_id: str, valid_ids: set[str]) -> None:
        super().__init__(
            f"LLM cited chunk '{cited_id}' not in retrieved set",
            error_type="hallucinated_citation",
        )
        self.cited_id = cited_id
        self.valid_ids = valid_ids


class MalformedLLMOutputError(GenerationError):
    def __init__(self, raw_output: str, validation_error: str) -> None:
        super().__init__(
            f"LLM output failed validation: {validation_error}",
            error_type="malformed_output",
        )
        self.raw_output = raw_output
        self.validation_error = validation_error


class DuplicateDocumentError(FatalIngestionError):
    def __init__(self, content_hash: str) -> None:
        super().__init__(
            f"Document with hash {content_hash} already ingested",
            error_type="duplicate_document",
        )
        self.content_hash = content_hash


class JobNotFoundError(RAGBaseException):
    def __init__(self, job_id: str) -> None:
        super().__init__(f"Job {job_id} not found", error_type="job_not_found")
        self.job_id = job_id
