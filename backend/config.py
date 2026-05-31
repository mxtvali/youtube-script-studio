"""Application configuration.

Centralised settings for the YouTube Script Studio backend. Values are read
from the process environment / a local ``.env`` file via ``pydantic-settings``.

Every field has a sensible default so the app boots with no configuration and
without any network access or API keys. Secrets (API keys) are optional and
live only in the environment, never in code.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed application settings.

    Loaded once and cached via :func:`get_settings`. Reads from environment
    variables and an optional ``.env`` file in the working directory.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Core / provider selection -------------------------------------
    DEFAULT_PROVIDER: str = Field(
        default="openrouter",
        description="Default LLM provider name used when a model ref omits one.",
    )

    # --- Database -------------------------------------------------------
    DATABASE_URL: str = Field(
        default="sqlite:///./data/app.db",
        description="SQLAlchemy/SQLModel database URL.",
    )

    # --- Server ---------------------------------------------------------
    HOST: str = Field(default="127.0.0.1", description="Bind host for uvicorn.")
    PORT: int = Field(default=8000, description="Bind port for uvicorn.")

    # --- CORS -----------------------------------------------------------
    CORS_ORIGINS: List[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        description="Allowed CORS origins for the local frontend.",
    )

    # --- Per-role model overrides --------------------------------------
    # Each maps to a "provider:model" ref. When unset, the router falls back
    # to its built-in DEFAULT_MODELS for that role.
    MODEL_IDEA: Optional[str] = None
    MODEL_RESEARCH: Optional[str] = None
    MODEL_ARCHITECT: Optional[str] = None
    MODEL_WRITER: Optional[str] = None
    MODEL_CRITIC: Optional[str] = None
    MODEL_LINTER: Optional[str] = None
    MODEL_VISION: Optional[str] = None

    # --- Optional third-party keys -------------------------------------
    PERPLEXITY_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_cors(cls, value: object) -> object:
        """Allow CORS_ORIGINS to be given as a comma-separated string.

        ``pydantic-settings`` natively parses JSON lists, but a plain
        comma-separated env value is friendlier, so support both.
        """
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return value  # let pydantic parse JSON
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached :class:`Settings` instance."""
    return Settings()


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    settings = get_settings()
    print("DEFAULT_PROVIDER:", settings.DEFAULT_PROVIDER)
    print("DATABASE_URL:", settings.DATABASE_URL)
    print("CORS_ORIGINS:", settings.CORS_ORIGINS)
