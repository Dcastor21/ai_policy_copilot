from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # OpenRouter serves an OpenAI-compatible API, so the openai SDK talks to it.
    openrouter_api_key: SecretStr | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    # ":free" models cost nothing but are rate limited (see README).
    llm_model: str = "google/gemma-4-31b-it:free"
    embedding_model: str = "nvidia/nemotron-3.5-embed-8b:free"
    chunk_size: int = 500
    chunk_overlap: int = 50
    top_k_results: int = 4
    upload_dir: str = "uploads"
    index_path: str = "faiss_index"

    # extra="ignore": a leftover key in .env (e.g. an old OPENAI_API_KEY) must not crash startup.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
