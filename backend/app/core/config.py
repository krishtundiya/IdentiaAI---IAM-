from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralised application settings loaded from environment variables."""

    app_name: str = "IDENTIA AI"
    environment: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./identia_ai.db"
    cors_origins: str = "http://localhost:5173"

    # Authentication. The default key is for local development ONLY; any other
    # environment must supply SECRET_KEY (enforced by `validate_secret_key`).
    secret_key: str = "dev-only-insecure-secret-key-change-me-0123456789"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    login_max_failures: int = 5
    login_lockout_seconds: int = 900

    # AI: "mock" (default, offline, deterministic) or "gemini" (optional, needs a key).
    ai_provider: str = "mock"
    gemini_api_key: str = Field(
        default="", validation_alias=AliasChoices("GEMINI_API_KEY", "LLM_API_KEY")
    )
    gemini_model: str = "gemini-2.5-flash"
    ai_timeout_seconds: float = 20.0
    # If the external provider fails (no key, quota, timeout, bad output), use the mock
    # provider and record why, instead of returning an error.
    ai_fallback_to_mock: bool = True
    ai_requests_per_minute: int = 20

    # Knowledge base uploads. Files are stored under generated names, never the user's.
    knowledge_storage_dir: str = "./storage/knowledge"
    knowledge_max_upload_mb: int = 5
    knowledge_max_pages: int = 200

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @property
    def is_development(self) -> bool:
        return self.environment.lower() == "development"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


DEFAULT_SECRET_KEY = Settings.model_fields["secret_key"].default


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.is_development and (
        settings.secret_key == DEFAULT_SECRET_KEY or len(settings.secret_key) < 32
    ):
        raise RuntimeError("SECRET_KEY must be set to a strong value outside development.")
    return settings
