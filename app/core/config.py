"""
Enterprise AI Knowledge Assistant — Application Core Configuration.

Uses pydantic-settings to load all configuration from environment variables
with type validation and sensible defaults. No hardcoded secrets.
"""

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    pydantic-settings automatically reads from .env file and validates types.
    This is the single source of truth for all configuration.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Database ────────────────────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://assistant_user:assistant_password@postgres:5432/assistant_db"

    # ── Redis ───────────────────────────────────────────────────────────
    redis_url: str = "redis://redis:6379/0"

    # ── Qdrant ──────────────────────────────────────────────────────────
    qdrant_url: str = "http://qdrant:6333"
    qdrant_collection_name: str = "documents"

    # ── JWT Auth ────────────────────────────────────────────────────────
    jwt_secret: str = "change-me-to-a-random-64-char-hex-string"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # ── Groq ──────────────────────────────────────────────────────────
    groq_api_key: str = ""  # Empty = use mock LLM
    groq_model: str = "llama3-8b-8192"
    groq_embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimension: int = 384
    use_local_embeddings: bool = False

    # ── RAG Pipeline ────────────────────────────────────────────────────
    chunk_size: int = 512
    chunk_overlap: int = 64
    retrieval_top_k: int = 5

    # ── Application ─────────────────────────────────────────────────────
    app_title: str = "Enterprise AI Knowledge Assistant"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000,http://localhost:8000"
    max_upload_size_mb: int = 50

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS origins into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",")]

    @property
    def max_upload_size_bytes(self) -> int:
        """Convert MB to bytes for file size validation."""
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def has_groq_key(self) -> bool:
        """Check if a real GROQ API key is configured."""
        return bool(self.groq_api_key and self.groq_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    """
    Cached settings instance — created once per process.
    Using lru_cache ensures we don't re-read .env on every request.
    """
    return Settings()
