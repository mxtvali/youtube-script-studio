"""Multi-provider, OpenAI-compatible LLM router.

Every LLM call in the app goes through this router. It is role-based: each
role (idea, research, architect, writer, critic, linter, vision) maps to a
``"provider:model"`` reference. Providers are resolved from the environment so
the user can point any role at any OpenAI-compatible gateway.

Default setup
-------------
The app is **OpenAI-compatible first and vendor-neutral**. By default every
role talks to your *local* OpenAI-compatible gateway (LM Studio / llama.cpp /
LiteLLM / text-generation-webui / your own proxy) at ``http://localhost:8080/v1``.
Whatever model your gateway serves (Gemini or anything else) is up to you.

Nothing is locked to any vendor:

* ``DEFAULT_PROVIDER`` (default ``"local"``) and ``DEFAULT_MODEL`` (default
  ``"gemini"``) set the fallback ``provider:model`` for every role.
* ``PROVIDER_LOCAL_BASE_URL`` points the ``local`` provider at your endpoint.
* OpenRouter, OpenAI, Google's hosted Gemini, or any custom gateway are all
  **optional** - enable one only if you decide to, by setting its key/base URL
  and pointing a role at it via a ``MODEL_<ROLE>`` override.

Design goals
------------
* **Lazy clients** - the ``openai`` package is imported *inside* methods so this
  module imports cleanly with no dependencies, no network and no API keys.
* **Multi-provider** - resolve ``PROVIDER_<NAME>_BASE_URL`` and
  ``PROVIDER_<NAME>_API_KEY`` from env, falling back to known base URLs.
* **Override-friendly** - ``MODEL_<ROLE>`` env vars override the defaults.

Example::

    from backend.llm.router import for_role
    llm = for_role("writer")
    print(llm.chat([{"role": "user", "content": "Hello"}]))
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, Iterator, Tuple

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

# Fallbacks used only when the corresponding env var is unset.
_FALLBACK_PROVIDER = "local"
_FALLBACK_MODEL = "gemini"
_FALLBACK_LOCAL_BASE_URL = "http://localhost:8080/v1"

# Known OpenAI-compatible base URLs keyed by provider name.
# 'local' is the default: your own OpenAI-compatible gateway on localhost.
# Everything else is optional/opt-in and only used if you reference it.
_KNOWN_BASE_URLS: Dict[str, str] = {
    "local": _FALLBACK_LOCAL_BASE_URL,
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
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


def _default_provider() -> str:
    """The provider used when a model ref has no ``provider:`` prefix."""
    return os.environ.get("DEFAULT_PROVIDER", _FALLBACK_PROVIDER).strip().lower()


def _default_model() -> str:
    """The model name used for any role without a ``MODEL_<ROLE>`` override."""
    return os.environ.get("DEFAULT_MODEL", _FALLBACK_MODEL).strip()


def _default_model_ref() -> str:
    """The full ``provider:model`` fallback for every role."""
    return f"{_default_provider()}:{_default_model()}"


@dataclass(frozen=True)
class Provider:
    """An OpenAI-compatible provider endpoint.

    Attributes:
        name: Lower-cased provider key (e.g. ``"local"``).
        base_url: OpenAI-compatible base URL for the provider.
        api_key: API key for the provider, if configured (may be ``None``).
    """

    name: str
    base_url: str
    api_key: str | None = None


def _split(model_ref: str) -> Tuple[str, str]:
    """Split a ``"provider:model"`` reference into ``(provider, model)``.

    If no provider prefix is present, ``DEFAULT_PROVIDER`` (env, defaulting to
    ``"local"``) is used. Model names may themselves contain ``":"`` or ``"/"``
    (e.g. ``"anthropic/claude-3.5-sonnet"``), so only the first colon is treated
    as the provider separator.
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
    return _default_provider(), ref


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
    # Fallbacks: pull keys from canonical env vars when not set explicitly.
    if not api_key:
        if key == "local":
            # Local OpenAI-compatible servers usually ignore the key entirely.
            api_key = "sk-local"
        elif key == "openai":
            api_key = os.environ.get("OPENAI_API_KEY")
        elif key == "gemini":
            api_key = os.environ.get("GEMINI_API_KEY")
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

    def chat(self, messages: list[Dict[str, object]]) -> str:
        """Send ``messages`` and return the assistant's full text response."""
        client = self._client()
        response = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
        )
        return response.choices[0].message.content or ""

    def stream(self, messages: list[Dict[str, object]]) -> Iterator[str]:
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
    otherwise from :func:`_default_model_ref` (``DEFAULT_PROVIDER:DEFAULT_MODEL``).
    Every role therefore points at your local gateway out of the box, and any
    single role can be sent elsewhere with one env var.
    """
    key = role.strip().lower()
    override = os.environ.get(f"MODEL_{key.upper()}")
    model_ref = override or _default_model_ref()
    temperature = _DEFAULT_TEMPERATURES.get(key, 0.7)
    return LLM(role=key, model_ref=model_ref, temperature=temperature)


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    for _role in ROLES:
        _llm = for_role(_role)
        print(f"{_role:<10} -> {_llm.model_ref} (temp={_llm.temperature})")
