"""应用配置。

所有环境变量只在这里读一次，业务代码一律 ``from app.core.config import settings``，
不许出现 ``os.environ[...]``（指南 2.1 的协作硬规则）。

本地开发复制根目录 ``.env.example`` 为 ``.env``；容器里变量由 compose 注入。
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # 本地在 apps/api 下启动，容器里在 /app；两个位置都试一下，找不到就用默认值
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- 应用 ----
    APP_NAME: str = "学智图谱 API"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = True
    API_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # ---- 存储 ----
    DATABASE_URL: str = "postgresql+psycopg://xuezhi:xuezhi@127.0.0.1:5432/xuezhi"
    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    CHROMA_HOST: str = "127.0.0.1"
    CHROMA_PORT: int = 8001
    UPLOAD_DIR: str = "./data/uploads"
    MAX_UPLOAD_MB: int = 50

    # ---- 模型 ----
    LLM_PROVIDER: str = "deepseek"  # deepseek | qwen | ollama | cached
    LLM_BASE_URL: str = "https://api.deepseek.com"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "deepseek-chat"
    LLM_TEMPERATURE: float = 0.1

    EMBEDDING_PROVIDER: str = "ollama"
    EMBEDDING_MODEL: str = "bge-m3"
    EMBEDDING_DIM: int = 1024

    # ---- 认证 ----
    JWT_SECRET: str = "change-me-please"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_MINUTES: int = 120
    REFRESH_TOKEN_DAYS: int = 14

    # ---- 演示 ----
    DEMO_MODE: int = 0  # 1 = LLM 走 fixtures 缓存、解析读预置结果

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
