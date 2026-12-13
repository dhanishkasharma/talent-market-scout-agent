"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for the Talent Market Scout Agent."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM configuration
    llm_provider: str = Field(default="gemini", description="Primary LLM provider: gemini | openai | anthropic")
    llm_model: str = Field(default="", description="Optional model override for primary provider")
    llm_fallback_provider: str = Field(default="", description="Optional fallback provider")
    llm_fallback_model: str = Field(default="", description="Optional fallback model")

    google_api_key: str = Field(default="")
    openai_api_key: str = Field(default="")
    anthropic_api_key: str = Field(default="")

    # Adzuna API configuration
    adzuna_app_id: str = Field(default="")
    adzuna_app_key: str = Field(default="")
    adzuna_timeout_seconds: float = Field(default=15.0)
    adzuna_base_url: str = Field(default="https://api.adzuna.com/v1/api/jobs")

    # Agent & analytics tuning
    min_postings_threshold: int = Field(default=15, ge=1)
    max_search_retries: int = Field(default=2, ge=0, le=2)
    batch_size: int = Field(default=40, ge=5, le=100)
    default_currency: str = Field(default="USD")

    # Server / CORS
    backend_host: str = Field(default="0.0.0.0")
    backend_port: int = Field(default=8000)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def has_adzuna_credentials(self) -> bool:
        return bool(self.adzuna_app_id.strip() and self.adzuna_app_key.strip())

    def has_llm_credentials(self, provider: str | None = None) -> bool:
        target = (provider or self.llm_provider).strip().lower()
        if target == "gemini":
            return bool(self.google_api_key.strip())
        if target == "openai":
            return bool(self.openai_api_key.strip())
        if target == "anthropic":
            return bool(self.anthropic_api_key.strip())
        return False


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
