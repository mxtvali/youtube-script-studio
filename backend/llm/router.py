"""Multi-provider, OpenAI-compatible LLM router.

Every LLM call in the app goes through this router. It is role-based: each
role (idea, research, architect, writer, critic, linter, vision) maps to a
``"provider:model"`` reference. Providers are resolved from the environment so
the user can point any role at any OpenAI-compatible gateway.

Default setup
-------------
The app is OpenAI-compatible *first*. By default **every role runs on Gemini**
through Google's OpenAI-compatible endpoint
(``https://generativelanguage.googleapis.com/v1beta/openai/``), authenticated
with ``GEMINI_API_KEY``. OpenRouter, OpenAI and any custom gateway are fully
supported but **optional** - enable them only if you choose to, by setting
their keys and pointing a role at them via a ``MODEL_<ROLE>`` override or by
changing ``DEFAULT_PROVIDER``.

Design goals
------------
* **Lazy clients** - the ``openai`` package is imported *inside* methods so this
  module imports cleanly with no dependencies, no network and no API keys.
* **Multi-provider** - resolve ``PROVIDER_<NAME>_BASE_URL`` and
  ``PROVIDER_<NAME>_API_KEY`` from env, falling back to known base URLs.
* **Override-friendly** - ``MODEL_<ROLE>`` env vars override ``DEFAULT_MODELS``.

Example::

    from backend.llm.router import for_role
    llm = for_role("writer")
    print(llm.chat([{"role": "user", "content": "Hello"}]))
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Tuple

# --- Roles ------------------------------------------------------------------
ROLES: Tuple[str, ...] = (
    "idea",
    "research",
    "architect",
    "writer",
    "critic",
    "linter",
    "vision",
)

# Known OpenAI-compatible base URLs keyed by provider name.
# 'gemini' is the default provider: Google's OpenAI-compatible Gemini endpoint.
# 'openrouter' and 'openai' are optional, opt-in providers.
_KNOWN_BASE_URLS: Dict[str, str] = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
}

# Default "provider:model" reference per role. Overridable via MODEL_<ROLE> env.
# Everything defaults to Gemini through its OpenAI-compatible endpoint. Swap any
# single role to another provider (e.g. "openrouter:...") whenever you want.
DEFAULT_MODELS: Dict[str, str] = {
    "idea": "gemini:gemini-2.5-flash",
    "research": "gemini:gemini-2.5-flash",
    "architect": "gemini:gemini-2.5-pro",
    "writer": "gemini:gemini-2.5-pro",
    "critic": "gemini:gemini-2.5-pro",
    "linter": "gemini:gemini-2.5-flash",
    "vision": "gemini:gemini-2.5-flash",
}

# Sensible per-role temperatures. Writers run hot, linters run cold.
_DEFAULT_TEMPERATURES: Dict[str, float] = {
    "idea": 0.9,
    "research": 0.3,
    "architect": 0.6,
    "writer": 0.85,
    "critic": 0.4,
    "linter": 0.0,
    "vision": 0.4,
}


class RouterError(RuntimeError):
    """Raised when a provider or model reference cannot be resolved/used."""


@dataclass(frozen=True)
class Provider:
    """An OpenAI-compatible provider endpoint.

    Attributes:
        name: Lower-cased provider key (e.g. ``"gemini"``).
        base_url: OpenAI-compatible base URL for the provider.
        api_key: API key for the provider, if configured (may be ``None``).
    """

    name: str
    base_url: str
    api_key: str | None = None


def _split(model_ref: str) -> Tuple[str, str]:
    """Split a ``"provider:model"`` reference into ``(provider, model)``.

    If no provider prefix is present, ``DEFAULT_PROVIDER`` (env, defaulting to
    ``"gemini"``) is used. Model names may themselves contain ``":"`` or
    ``"/"`` (e.g. ``"anthropic/claude-3.5-sonnet"``), so only the first colon
    is treated as the provider separator.
    """
    ref = (model_ref or "").strip()
    if not ref:
        raise RouterError("Empty model reference")
    if ":" in ref:
        provider, model = ref.split(":", 1)
        provider = provider.strip().lower()
        model = model.strip()
        if provider and model:
            return provider, model
    default_provider = os.environ.get("DEFAULT_PROVIDER", "gemini").strip().lower()
    return default_provider, ref


def _resolve_provider(name: str) -> Provider:
    """Resolve a :class:`Provider` from environment variables.

    Reads ``PROVIDER_<NAME>_BASE_URL`` and ``PROVIDER_<NAME>_API_KEY``. When the
    base URL is not set, falls back to :data:`_KNOWN_BASE_URLS`. The API key is
    optional at import/resolve time and only required when a request is made.
    """
    key = name.strip().lower()
    env_name = key.upper()
    base_url = os.environ.get(f"PROVIDER_{env_name}_BASE_URL")
    api_key = os.environ.get(f"PROVIDER_{env_name}_API_KEY")
    if not base_url:
        base_url = _KNOWN_BASE_URLS.get(key)
    if not base_url:
        raise RouterError(
            f"No base URL for provider '{key}'. Set PROVIDER_{env_name}_BASE_URL."
        )
    # Common fallbacks: pull keys from canonical env vars when not set explicitly.
    if not api_key:
        if key == "gemini":
            api_key = os.environ.get("GEMINI_API_KEY")
        elif key == "openai":
            api_key = os.environ.get("OPENAI_API_KEY")
    return Provider(name=key, base_url=base_url, api_key=api_key)


@dataclass
class LLM:
    """A configured LLM bound to a role and a ``"provider:model"`` reference.

    Use :func:`for_role` to build instances. The OpenAI client is created
    lazily on first use, so constructing an :class:`LLM` never touches the
    network or requires any package/key to be present.
    """

    role: str
    model_ref: str
    temperature: float = 0.7
    _provider: Provider | None = field(default=None, init=False, repr=False)
    _model: str | None = field(default=None, init=False, repr=False)

    @property
    def provider(self) -> Provider:
        """Resolve and cache the provider for this LLM's model reference."""
        if self._provider is None:
            provider_name, model = _split(self.model_ref)
            self._provider = _resolve_provider(provider_name)
            self._model = model
        return self._provider

    @property
    def model(self) -> str:
        """The bare model name (without the provider prefix)."""
        if self._model is None:
            _ = self.provider  # populates _model as a side effect
        assert self._model is not None
        return self._model

    def _client(self):
        """Build an OpenAI-compatible client lazily.

        The ``openai`` import lives here so importing this module never
        requires the package or network access.
        """
        try:
            from openai import OpenAI  # type: ignore import-not-found
        except ImportError as exc:  # pragma: no cover - depends on env
            raise RouterError(
                "The 'openai' package is required to make LLM calls. "
                "Install it via requirements.txt."
            ) from exc
        provider = self.provider
        if not provider.api_key:
            raise RouterError(
                f"No API key for provider '{provider.name}'. "
                f"Set PROVIDER_{provider.name.upper()}_API_KEY."
            )
        return OpenAI(base_url=provider.base_url, api_key=provider.api_key)

    def chat(self, messages: List[Dict[str, object]]) -> str:
        """Send ``messages`` and return the assistant's full text response."""
        client = self._client()
        response = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
        )
        return response.choices[0].message.content or ""

    def stream(self, messages: List[Dict[str, object]]) -> Iterator[str]:
        """Send ``messages`` and yield response text deltas as they arrive."""
        client = self._client()
        stream = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            stream=True,
        )
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            content = getattr(delta, "content", None)
            if content:
                yield content


def for_role(role: str) -> LLM:
    """Build an :class:`LLM` for ``role``.

    The model reference is taken from the ``MODEL_<ROLE>`` env var when set,
    otherwise from :data:`DEFAULT_MODELS`. Unknown roles are allowed as long as
    a ``MODEL_<ROLE>`` override is provided.
    """
    key = role.strip().lower()
    override = os.environ.get(f"MODEL_{key.upper()}")
    model_ref = override or DEFAULT_MODELS.get(key)
    if not model_ref:
        raise RouterError(
            f"Unknown role '{key}' and no MODEL_{key.upper()} override set."
        )
    temperature = _DEFAULT_TEMPERATURES.get(key, 0.7)
    return LLM(role=key, model_ref=model_ref, temperature=temperature)


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    for _role in ROLES:
        _llm = for_role(_role)
        print(f"{_role:<10} -> {_llm.model_ref} (temp={_llm.temperature})")
