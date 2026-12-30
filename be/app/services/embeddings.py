from langchain_openai import OpenAIEmbeddings

from app.core.config import settings


def get_embeddings() -> OpenAIEmbeddings:
    """Embeddings client for OpenRouter. Ingestion and retrieval must share it,
    because vectors from different models can't be compared."""
    return OpenAIEmbeddings(
        model=settings.embedding_model,
        api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
        # By default LangChain sends tiktoken token IDs, which only OpenAI's
        # own models accept. Send plain text instead.
        check_embedding_ctx_length=False,
    )
