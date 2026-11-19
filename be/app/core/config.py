from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    openai_api_key: SecretStr | None = None
    llm_model: str = "gpt-4.1-mini"
    chunk_size: int = 500
    chunk_overlap: int = 50
    top_k_results: int = 4
    upload_dir: str = "uploads"
    index_path: str = "faiss_index"

    model_config = SettingsConfigDict(env_file=".env")

settings = Settings()
