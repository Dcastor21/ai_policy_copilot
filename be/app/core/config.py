from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # OpenRouter serves an OpenAI-compatible API, so the openai SDK talks to it.
    openrouter_api_key: SecretStr | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    # ":free" models cost nothing but are rate limited and sometimes down (see README).
    llm_model: str = "nvidia/nemotron-3.5-lightning:free"
    # Tried in order by OpenRouter when llm_model is down or rate limited.
    # "openrouter/free" picks any free model that's available.
    llm_fallback_models: list[str] = ["google/gemma-4-31b-it:free", "openrouter/free"]
    # Off by default: with it on, reasoning models used up max_tokens and answered nothing.
    llm_reasoning: bool = False
    # Not free, but $0.005 per 1M tokens (a 50-page PDF costs about $0.0001).
    # The only free embedding model was unavailable, and embeddings can't fall
    # back to another model: vectors from different models aren't comparable.
    # Max 512 tokens per text, so keep CHUNK_SIZE under ~1500 characters.
    embedding_model: str = "baai/bge-base-en-v1.5"
    chunk_size: int = 500
    chunk_overlap: int = 50
    top_k_results: int = 4
    upload_dir: str = "uploads"
    index_path: str = "faiss_index"

    # extra="ignore": a leftover key in .env (e.g. an old OPENAI_API_KEY) must not crash startup.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
