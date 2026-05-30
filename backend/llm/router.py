"""LLM router for YouTube Script Studio.

Единственная точка входа для ВСЕХ вызовов моделей. Все провайдеры —
OpenAI-compatible (OpenRouter, OpenAI, или любой кастомный OpenAI-совместимый
шлюз, где у тебя лежат модели). Смена модели = смена одной env-переменной.

- Роль -> "provider:model" живёт в DEFAULT_MODELS (переопределяется через env).
- Провайдер -> (base_url, api_key) резолвится из env, чтобы ключи никогда не
  лежали в коде.

Пример:
    from llm.router import for_role
    writer = for_role("writer")
    text = writer.chat("Напиши хук", system="Ты сценарист...")
    for token in writer.stream("..."): ...
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Iterator

from openai import OpenAI

# --- Реестр ролей ------------------------------------------------------------
# Формат: "<provider>:<model>". Имя провайдера мапится на env-эндпоинт.
DEFAULT_MODELS: dict[str, str] = {
    "idea":      os.getenv("MODEL_IDEA",      "openrouter:google/gemini-2.5-flash"),
    "research":  os.getenv("MODEL_RESEARCH",  "openrouter:google/gemini-3-pro"),
    "architect": os.getenv("MODEL_ARCHITECT", "openrouter:anthropic/claude-sonnet-4.5"),
    "writer":    os.getenv("MODEL_WRITER",    "openrouter:anthropic/claude-sonnet-4.5"),
    "critic":    os.getenv("MODEL_CRITIC",    "openrouter:openai/gpt-5.1"),
}

# Провайдер по умолчанию, если у model id нет префикса "provider:".
DEFAULT_PROVIDER = os.getenv("DEFAULT_PROVIDER", "openrouter")

# Встроенные base_url для известных провайдеров. Любой переопределяется через
# PROVIDER_<NAME>_BASE_URL. Кастомному провайдеру достаточно двух env-переменных.
_KNOWN_BASE_URLS: dict[str, str] = {
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
}


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    api_key: str


def _resolve_provider(name: str) -> Provider:
    """Резолвит base_url + api_key провайдера из окружения."""
    name = name.lower()
    env = name.upper()
    base_url = os.getenv(f"PROVIDER_{env}_BASE_URL") or _KNOWN_BASE_URLS.get(name)
    api_key = (
        os.getenv(f"PROVIDER_{env}_API_KEY")
        or os.getenv(f"{env}_API_KEY")
        or os.getenv("OPENAI_API_KEY", "")
    )
    if not base_url:
        raise ValueError(
            f"Нет base_url для провайдера '{name}'. Задай PROVIDER_{env}_BASE_URL."
        )
    return Provider(name=name, base_url=base_url, api_key=api_key)


def _split(model_ref: str) -> tuple[str, str]:
    if ":" in model_ref:
        provider, model = model_ref.split(":", 1)
        return provider, model
    return DEFAULT_PROVIDER, model_ref


@dataclass
class LLM:
    """Тонкий OpenAI-совместимый клиент, привязанный к роли."""

    role: str = "writer"
    temperature: float = 0.8
    model_ref: str | None = None

    def __post_init__(self) -> None:
        self.model_ref = self.model_ref or DEFAULT_MODELS.get(self.role)
        if not self.model_ref:
            raise ValueError(f"Неизвестная роль '{self.role}' и не задан model_ref.")
        provider_name, self._model = _split(self.model_ref)
        self._provider = _resolve_provider(provider_name)
        self._client = OpenAI(
            base_url=self._provider.base_url,
            api_key=self._provider.api_key or "missing",
        )

    @property
    def model(self) -> str:
        return self._model

    def _messages(self, prompt: str, system: str | None):
        msgs: list[dict] = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.append({"role": "user", "content": prompt})
        return msgs

    def chat(self, prompt: str, *, system: str | None = None, **kw) -> str:
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=self._messages(prompt, system),
            temperature=kw.pop("temperature", self.temperature),
            **kw,
        )
        return resp.choices[0].message.content or ""

    def stream(self, prompt: str, *, system: str | None = None, **kw) -> Iterator[str]:
        stream = self._client.chat.completions.create(
            model=self._model,
            messages=self._messages(prompt, system),
            temperature=kw.pop("temperature", self.temperature),
            stream=True,
            **kw,
        )
        for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta


def for_role(role: str, **kw) -> LLM:
    """Фабрика: LLM-клиент для роли пайплайна (idea/research/architect/writer/critic)."""
    return LLM(role=role, **kw)
