"""Центральный конфиг бэкенда. Грузит .env и отдаёт настройки."""
from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()


class Settings(BaseModel):
    app_name: str = "YouTube Script Studio"
    env: str = os.getenv("APP_ENV", "dev")
    db_url: str = os.getenv("DB_URL", "sqlite:///./script_studio.db")

    # Gemini (нативный анализ видео живёт в backend/analysis)
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    model_pass1: str = os.getenv("MODEL_PASS1", "gemini-3.5-flash")
    model_pass2: str = os.getenv("MODEL_PASS2", "gemini-3.1-pro")

    # Опциональный deep-research провайдер
    perplexity_api_key: str = os.getenv("PERPLEXITY_API_KEY", "")

    default_provider: str = os.getenv("DEFAULT_PROVIDER", "openrouter")


@lru_cache
def get_settings() -> Settings:
    return Settings()
