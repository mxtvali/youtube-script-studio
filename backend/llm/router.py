"""Роутер LLM: единый клиент к любой модели через OpenAI-совместимый API.

Все модели (Gemini, Claude, GPT, Perplexity, ...) дёргаем через OpenRouter
одним клиентом. Меняем модель — меняем строку, логику не трогаем.

Роль в пайплайне -> модель по умолчанию (можно переопределить через env,
например MODEL_WRITER=google/gemini-3.1-pro).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Iterator

from openai import OpenAI

# Роль -> модель по умолчанию (OpenRouter-идентификаторы).
DEFAULT_MODELS: dict[str, str] = {
    "idea": "anthropic/claude-3.7-sonnet",          # чат генерации идей
    "research": "google/gemini-3.1-pro",            # глубокий ресёрч
    "research_alt": "perplexity/sonar-deep-research",  # альтернативный ресёрч
    "architect": "anthropic/claude-3.7-sonnet",     # архитектор сценария
    "writer": "google/gemini-3.1-pro",              # сценарист
    "critic": "anthropic/claude-3.7-sonnet",        # критик / анти-слоп
}


def model_for(role: str) -> str:
    """Модель для роли: env MODEL_<ROLE> важнее дефолта."""
    env = os.environ.get(f"MODEL_{role.upper()}")
    return env or DEFAULT_MODELS.get(role, DEFAULT_MODELS["writer"])


@dataclass
class LLM:
    """Тонкая обёртка над OpenAI-совместимым клиентом (OpenRouter)."""

    base_url: str = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    api_key: str = os.environ.get("OPENROUTER_API_KEY", "")

    def _client(self) -> OpenAI:
        return OpenAI(base_url=self.base_url, api_key=self.api_key)

    def chat(self, role: str, messages: list[dict], **kw) -> str:
        """Один ответ целиком."""
        resp = self._client().chat.completions.create(
            model=model_for(role), messages=messages, **kw
        )
        return resp.choices[0].message.content or ""

    def stream(self, role: str, messages: list[dict], **kw) -> Iterator[str]:
        """Потоковый ответ (для живого чата / SSE)."""
        stream = self._client().chat.completions.create(
            model=model_for(role), messages=messages, stream=True, **kw
        )
        for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
