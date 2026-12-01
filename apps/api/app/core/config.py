"""Application configuration loaded from environment variables and .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    """Typed runtime settings for FastAPI and Celery workers."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql+psycopg://churnbrief:churnbrief_dev_password@127.0.0.1:5432/churnbrief"
    )
    redis_url: str = Field(default="redis://127.0.0.1:6379/0")
    worker_wake_url: str | None = None
    secret_key: str = Field(default="dev-only-secret-key-replace-before-any-shared-deployment")
    csrf_secret: str = Field(default="dev-only-csrf-secret-replace-before-any-shared-deployment")
    session_ttl_hours: int = Field(default=8, ge=1)
    cookie_secure: bool = Field(default=False)
    cookie_samesite: Literal["lax", "strict", "none"] = Field(default="lax")
    web_origin: str = Field(default="http://localhost:3000")
    next_public_api_url: str = Field(default="http://localhost:8000")
    model_dir: str = Field(default="models")
    expected_model_version: str = Field(default="v1")
    mlflow_tracking_uri: str = Field(default="http://127.0.0.1:5000")
    risk_high_threshold: float = Field(default=0.50, ge=0.0, le=1.0)
    risk_medium_threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    max_upload_mb: int = Field(default=20, ge=1)
    max_upload_rows: int = Field(default=50000, ge=1)
    max_scoring_attempts: int = Field(default=3, ge=1)
    demo_analyst_password: str = Field(default="change-me-analyst-password")
    demo_manager_password: str = Field(default="change-me-manager-password")

    @property
    def resolved_model_dir(self) -> Path:
        """Resolve MODEL_DIR relative to the repository root when not absolute."""
        candidate = Path(self.model_dir)
        if candidate.is_absolute():
            return candidate
        return (REPO_ROOT / candidate).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
