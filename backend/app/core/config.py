"""Centralized application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings validated by Pydantic v2."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "DeployLens"
    environment: str = "development"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    frontend_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000"

    # Security
    secret_key: str = Field(
        default="dev-only-insecure-secret-key-change-me-32-chars",
        min_length=16,
    )
    encryption_key: str = ""
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7
    cookie_secure: bool = False
    jwt_algorithm: str = "HS256"

    # Database
    database_url: str = (
        "postgresql+psycopg://deploylens:deploylens_dev_password@localhost:5432/deploylens"
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        """Ensure managed Postgres URLs (postgres:// or postgresql://) use psycopg3."""
        if isinstance(v, str):
            if v.startswith("postgres://"):
                return "postgresql+psycopg://" + v[len("postgres://"):]
            if v.startswith("postgresql://"):
                return "postgresql+psycopg://" + v[len("postgresql://"):]
        return v

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    # Mock / Local Demo Mode
    mock_github_mode: bool = True
    seed_demo_data_on_startup: bool = True

    # GitHub App
    github_app_id: str = ""
    github_app_slug: str = ""
    github_private_key_path: str = ""
    github_private_key: str = ""
    github_webhook_secret: str = ""
    github_api_base_url: str = "https://api.github.com"

    # AI Provider
    llm_provider: str = "mock"  # mock | openai | anthropic | gemini | disabled
    llm_model: str = ""
    llm_timeout_seconds: int = 30
    llm_max_log_chars: int = 12000
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    anthropic_api_key: str = ""
    gemini_api_key: str = ""

    # Log processing, retention, rate limiting
    max_log_bytes_per_job: int = 5 * 1024 * 1024
    log_retention_days: int = 30
    rate_limit_per_minute: int = 60

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def has_github_credentials(self) -> bool:
        has_key = bool(self.github_private_key or self.github_private_key_path)
        return bool(self.github_app_id and has_key)

    @property
    def is_mock_mode(self) -> bool:
        return self.mock_github_mode or not self.has_github_credentials

    def load_github_private_key(self) -> str:
        """Load GitHub App PEM private key from inline env var or file path."""
        if self.github_private_key:
            return self.github_private_key.replace("\\n", "\n")
        if self.github_private_key_path:
            with open(self.github_private_key_path, "r", encoding="utf-8") as fh:
                return fh.read()
        return ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
