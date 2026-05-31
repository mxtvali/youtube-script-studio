"""Multi-provider, OpenAI-compatible LLM router.

Every LLM call in the app goes through this router. It is role-based: each
role (idea, research, architect, writer, critic, linter, vision) maps to a
``"provider:model"`` reference. Providers are resolved from configuration so
the user can point any role at any OpenAI-compatible gateway.

Configuration precedence
------------------------
Config keys (``DEFAULT_PROVIDER``, ``DEFAULT_MODEL``, ``MODEL_<ROLE>``,
``PROVIDER_<NAME>_BASE_URL``, ``PROVIDER_<NAME>_API_KEY``) are resolved via
:func:`_cfg`, which checks, in order:

1. **Runtime overrides** set by the in-app Settings page
   (:func:`set_runtime_config`).
2. **Persisted settings** loaded lazily from the ``Setting`` DB table.
3. **Environment variables** (``.env``).

This lets the user tune models live from the website without editing ``.env``,
while keeping ``.env`` as the source of truth on a cold boot.

Default setup
-------------
The app is **OpenAI-compatible first and vendor-neutral**. By default every
role talks to your *local* OpenAI-compatible gateway (LM Studio / llama.cpp /
LiteLLM / your own proxy) at ``http://localhost:8080/v1``. Whatever model your
gateway serves is up to you.

Design goals
------------
* **Lazy clients** - the ``openai`` package is imported *inside* methods so this
  module imports cleanly with no dependencies, no network and no API keys.
* **Import-safe DB access** - settings are loaded from the DB lazily and
  defensively, never at import time.

Example::

    from backend.llm.router import for_role
    llm = for_role("writer")
    print(llm.chat([{"role": "user", "content": "Hello"}]))
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, Optional, Tuple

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

# Fallbacks used only when the corresponding config key is unset.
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


# --------------------------------------------------------------------------- #
# Configuration resolution (runtime overrides > DB settings > environment)
# --------------------------------------------------------------------------- #
_RUNTIME_CONFIG: Dict[str, str] = {}
_DB_SETTINGS_LOADED = False


def set_runtime_config(mapping: Dict[str, Optional[str]]) -> None:
    """Apply live config overrides (called by the Settings API on save).

    Empty / ``None`` values are dropped so they fall through to DB/env.
    """
    global _DB_SETTINGS_LOADED
    _DB_SETTINGS_LOADED = True  # an explicit save supersedes lazy DB loading
    for key, value in mapping.items():
        if value is None or value == "":
            _RUNTIME_CONFIG.pop(key, None)
        else:
            _RUNTIME_CONFIG[key] = str(value)


def get_runtime_config() -> Dict[str, str]:
    """Return a copy of the current in-memory runtime overrides."""
    return dict(_RUNTIME_CONFIG)


def clear_runtime_config() -> None:
    """Drop all runtime overrides (mainly for tests)."""
    _RUNTIME_CONFIG.clear()


def _maybe_load_db_settings() -> None:
    """Load persisted settings from the DB into the runtime map once.

    Guarded so the router stays import-safe and usable with no DB present.
    Runs at most once per process; explicit saves via :func:`set_runtime_config`
    take precedence and short-circuit this.
    """
    global _DB_SETTINGS_LOADED
    if _DB_SETTINGS_LOADED:
        return
    _DB_SETTINGS_LOADED = True
    try:
        from sqlmodel import Session

        from backend.db import get_all_settings, get_engine

        with Session(get_engine()) as session:
            stored = get_all_settings(session)
        for key, value in (stored or {}).items():
            if value not in (None, "") and key not in _RUNTIME_CONFIG:
                _RUNTIME_CONFIG[key] = str(value)
    except Exception:  # pragma: no cover - defensive; DB optional
        pass


def _cfg(key: str, default: Optional[str] = None) -> Optional[str]:
    """Resolve a config key: runtime override > DB setting > env > default."""
    _maybe_load_db_settings()
    value = _RUNTIME_CONFIG.get(key)
    if value not in (None, ""):
        return value
    env_value = os.environ.get(key)
    if env_value not in (None, ""):
        return env_value
    return default


def _default_provider() -> str:
    """The provider used when a model ref has no ``provider:`` prefix."""
    return (_cfg("DEFAULT_PROVIDER", _FALLBACK_PROVIDER) or _FALLBACK_PROVIDER).strip().lower()


def _default_model() -> str:
    """The model name used for any role without a ``MODEL_<ROLE>`` override."""
    return (_cfg("DEFAULT_MODEL", _FALLBACK_MODEL) or _FALLBACK_MODEL).strip()


def _default_model_ref() -> str:
    """The full ``provider:model`` fallback for every role."""
    return f"{_default_provider()}:{_default_model()}"


@dataclass(frozen=True)
class Provider:
    """An OpenAI-compatible provider endpoint."""

    name: str
    base_url: str
    api_key: str | None = None


def _split(model_ref: str) -> Tuple[str, str]:
    """Split a ``"provider:model"`` reference into ``(provider, model)``.

    If no provider prefix is present, ``DEFAULT_PROVIDER`` is used. Model names
    may contain ``"/"`` (e.g. ``"anthropic/claude-3.5-sonnet"``), so only the
    first colon is treated as the provider separator.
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
    """Resolve a :class:`Provider` from configuration.

    Reads ``PROVIDER_<NAME>_BASE_URL`` and ``PROVIDER_<NAME>_API_KEY`` via
    :func:`_cfg`. When the base URL is not set, falls back to
    :data:`_KNOWN_BASE_URLS`. The API key is optional at resolve time and only
    required when a request is made.
    """
    key = name.strip().lower()
    env_name = key.upper()
    base_url = _cfg(f"PROVIDER_{env_name}_BASE_URL")
    api_key = _cfg(f"PROVIDER_{env_name}_API_KEY")
    if not base_url:
        base_url = _KNOWN_BASE_URLS.get(key)
    if not base_url:
        raise RouterError(
            f"No base URL for provider '{key}'. Set PROVIDER_{env_name}_BASE_URL."
        )
    # Fallbacks: pull keys from canonical config vars when not set explicitly.
    if not api_key:
        if key == "local":
            # Local OpenAI-compatible servers usually ignore the key entirely.
            api_key = "sk-local"
        elif key == "openai":
            api_key = _cfg("OPENAI_API_KEY")
        elif key == "gemini":
            api_key = _cfg("GEMINI_API_KEY")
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
        """Build an OpenAI-compatible client lazily."""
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

    The model reference is taken from the ``MODEL_<ROLE>`` config key when set,
    otherwise from :func:`_default_model_ref`.
    """
    key = role.strip().lower()
    override = _cfg(f"MODEL_{key.upper()}")
    model_ref = override or _default_model_ref()
    temperature = _DEFAULT_TEMPERATURES.get(key, 0.7)
    return LLM(role=key, model_ref=model_ref, temperature=temperature)


def test_role(role: str, model_ref: Optional[str] = None) -> Dict[str, Any]:
    """Ping a role (or an explicit ``model_ref``) and report reachability.

    Returns a JSON-friendly dict with ``ok``, resolved ``model_ref`` /
    ``provider`` / ``model``, ``latency_ms`` and either a ``sample`` reply or an
    ``error`` string. Never raises - failures are reported in the payload so
    the Settings page can surface them.
    """
    key = (role or "").strip().lower() or "idea"
    if model_ref:
        temperature = _DEFAULT_TEMPERATURES.get(key, 0.7)
        llm = LLM(role=key, model_ref=model_ref, temperature=temperature)
    else:
        llm = for_role(key)
    started = time.time()
    try:
        text = llm.chat(
            [
                {
                    "role": "system",
                    "content": "You are a connectivity probe. Reply with a single short word.",
                },
                {"role": "user", "content": "Reply with the word: pong"},
            ]
        )
        elapsed = int((time.time() - started) * 1000)
        return {
            "ok": True,
            "role": key,
            "model_ref": llm.model_ref,
            "provider": llm.provider.name,
            "model": llm.model,
            "latency_ms": elapsed,
            "sample": (text or "").strip()[:200],
        }
    except Exception as exc:
        elapsed = int((time.time() - started) * 1000)
        return {
            "ok": False,
            "role": key,
            "model_ref": getattr(llm, "model_ref", model_ref),
            "latency_ms": elapsed,
            "error": str(exc),
        }


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    for _role in ROLES:
        _llm = for_role(_role)
        print(f"{_role:<10} -> {_llm.model_ref} (temp={_llm.temperature})")
