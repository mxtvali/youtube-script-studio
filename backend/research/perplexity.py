"""Lazy Perplexity API client.

Perplexity exposes an OpenAI-compatible ``/chat/completions`` endpoint that
performs live web search and returns answer text plus a list of source
citations. This module wraps that endpoint with a thin, dependency-light
client.

Design goals:
- **Lazy**: ``httpx`` is imported only when a request is actually made, so the
  module imports cleanly with no network access and no API key.
- **Guarded**: missing keys raise a clear ``PerplexityError`` only at call
  time, never at import time. Use :pyattr:`PerplexityClient.available` to probe.
- **Typed**: results are returned as a :class:`PerplexityResult` pydantic model.
"""

from __future__ import annotations

import os
from typing import Any, Optional

from pydantic import BaseModel, Field

#: Default Perplexity API base URL.
PERPLEXITY_BASE_URL = "https://api.perplexity.ai"

#: Reasonable default model. ``sonar`` is the cheaper/faster option,
#: ``sonar-pro`` is the higher-quality search model.
DEFAULT_MODEL = "sonar-pro"

#: Models known to support online search via Perplexity.
KNOWN_MODELS = ("sonar", "sonar-pro")


class PerplexityError(RuntimeError):
    """Raised when a Perplexity request cannot be made or fails."""


class PerplexityResult(BaseModel):
    """Structured result of a single Perplexity search.

    Attributes:
        content: The natural-language answer text.
        citations: De-duplicated list of source URLs backing the answer.
        model: The model that produced the answer.
        query: The original query (echoed back for convenience).
    """

    content: str
    citations: list[str] = Field(default_factory=list)
    model: str = DEFAULT_MODEL
    query: str = ""


class PerplexityClient:
    """Thin lazy client around the Perplexity chat completions endpoint.

    Args:
        api_key: API key. Falls back to the ``PERPLEXITY_API_KEY`` env var.
        base_url: API base URL. Falls back to ``PERPLEXITY_BASE_URL`` env var,
            then to the module default.
        model: Default model name. Falls back to ``PERPLEXITY_MODEL`` env var,
            then to :data:`DEFAULT_MODEL`.
        timeout: Per-request timeout in seconds.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 60.0,
    ) -> None:
        self.api_key = api_key or os.environ.get("PERPLEXITY_API_KEY")
        self.base_url = (
            base_url
            or os.environ.get("PERPLEXITY_BASE_URL")
            or PERPLEXITY_BASE_URL
        ).rstrip("/")
        self.model = model or os.environ.get("PERPLEXITY_MODEL") or DEFAULT_MODEL
        self.timeout = timeout

    @property
    def available(self) -> bool:
        """Return ``True`` if an API key is configured."""
        return bool(self.api_key)

    def _require_key(self) -> str:
        if not self.api_key:
            raise PerplexityError(
                "PERPLEXITY_API_KEY is not set; cannot call Perplexity."
            )
        return self.api_key

    def _build_messages(
        self, query: str, system: Optional[str]
    ) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": query})
        return messages

    @staticmethod
    def _extract_citations(payload: dict[str, Any]) -> list[str]:
        """Pull citation URLs out of a Perplexity response payload.

        Perplexity has shipped citations in a few shapes over time; this
        handles both the top-level ``citations`` list and the richer
        ``search_results`` list, de-duplicating while preserving order.
        """
        seen: list[str] = []

        def _add(url: Optional[str]) -> None:
            if url and url not in seen:
                seen.append(url)

        for url in payload.get("citations", []) or []:
            if isinstance(url, str):
                _add(url)

        for item in payload.get("search_results", []) or []:
            if isinstance(item, dict):
                _add(item.get("url"))

        return seen

    def search(
        self,
        query: str,
        *,
        model: Optional[str] = None,
        system: Optional[str] = None,
        temperature: float = 0.2,
    ) -> PerplexityResult:
        """Run a single online search query.

        Args:
            query: The user/search question.
            model: Optional model override.
            system: Optional system prompt to steer the answer.
            temperature: Sampling temperature.

        Returns:
            A :class:`PerplexityResult` with answer text and citations.

        Raises:
            PerplexityError: If no API key is configured or the request fails.
        """
        self._require_key()
        use_model = model or self.model

        # Lazy import: keeps the module importable without httpx/network.
        try:
            import httpx
        except ImportError as exc:  # pragma: no cover - env-dependent
            raise PerplexityError("httpx is required to call Perplexity") from exc

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": use_model,
            "messages": self._build_messages(query, system),
            "temperature": temperature,
        }

        try:
            response = httpx.post(
                url, headers=headers, json=body, timeout=self.timeout
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:  # noqa: BLE001 - surface as one error type
            raise PerplexityError(f"Perplexity request failed: {exc}") from exc

        choices = payload.get("choices") or []
        content = ""
        if choices:
            message = choices[0].get("message") or {}
            content = message.get("content") or ""

        return PerplexityResult(
            content=content,
            citations=self._extract_citations(payload),
            model=use_model,
            query=query,
        )


def search(query: str, **kwargs: Any) -> PerplexityResult:
    """Module-level convenience wrapper around :class:`PerplexityClient`.

    Constructs a default client (reading env vars) and runs one search.
    """
    return PerplexityClient().search(query, **kwargs)


if __name__ == "__main__":  # pragma: no cover - manual smoke
    client = PerplexityClient()
    print(f"Perplexity available: {client.available} (base={client.base_url})")
