from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    demo_mode: bool = False
    local_integration: bool = False
    jwt_secret: SecretStr = SecretStr("")
    storage_root: str = str(ROOT / 'uploads')
    max_upload_mb: int = Field(default=50, ge=1, le=200)
    database_url: str = "postgresql+psycopg://xuezhi:xuezhi@127.0.0.1:5432/xuezhi"
    chroma_host: str = "127.0.0.1"
    chroma_port: int = 8001
    chroma_api_version: str = 'v1'
    ollama_base_url: str = "http://127.0.0.1:11434"
    embedding_model: str = "bge-m3"
    llm_provider: str = "deepseek"
    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "deepseek-chat"
    llm_temperature: float = 0.1
    rag_top_k: int = Field(default=5, ge=1, le=10)
    rag_vector_min_score: float = Field(default=0.35, ge=0, le=1)
    qa_timeout_seconds: float = Field(default=60, gt=0, le=300)


@lru_cache
def get_settings() -> Settings:
    return Settings()
