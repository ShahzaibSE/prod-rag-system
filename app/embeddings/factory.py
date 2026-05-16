from app.embeddings.interface import EmbeddingProvider


def create_embedding_provider() -> EmbeddingProvider:
    from app.core.config import settings

    provider_name = getattr(settings, "embedding_provider", "openai")
    if provider_name == "openai":
        from app.embeddings.providers.openai import OpenAIEmbeddingProvider

        return OpenAIEmbeddingProvider()
    raise ValueError(f"Unknown embedding provider: {provider_name}")
