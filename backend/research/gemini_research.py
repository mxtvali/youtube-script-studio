"""LLM-backed research via the role router.

This module performs *reasoning* research (synthesis, framing, gap-finding)
using whatever model is mapped to the ``research`` role in the OpenAI-compatible
router. It is provider-agnostic: the underlying model may be a Gemini model, an
OpenRouter model, or any model exposed via the configured gateway.

The router import is performed lazily inside functions so this module imports
cleanly even before ``backend/llm/router.py`` exists (parallel build) and with no
network or API keys.
"""

from __future__ import annotations

from typing import Any, Optional

#: System prompt that biases the research role toward dense, source-aware,
#: anti-slop output – the core value of the product.
DEFAULT_SYSTEM_PROMPT = (
    "You are a sharp research analyst for a YouTube scriptwriting studio. "
    "Produce dense, concrete, non-obvious findings. Prefer specific facts, "
    "numbers, named examples, tensions and surprising angles over generic "
    "summary. Never pad. Every sentence must carry weight."
)


class ResearchUnavailableError(RuntimeError):
    """Raised when the research role/router cannot be used."""


def _load_role(role: str = "research") -> Any:
    """Lazily resolve an LLM handle for ``role`` via the router.

    Returns:
        The router's LLM handle (exposes ``chat``/``stream``).

    Raises:
        ResearchUnavailableError: If the router cannot be imported or the role
            cannot be resolved (e.g. missing provider env at call time).
    """
    try:
        from backend.llm.router import for_role  # type: ignore
    except Exception as exc:  # noqa: BLE001 - router may not exist yet
        raise ResearchUnavailableError(
            f"LLM router unavailable for role '{role}': {exc}"
        ) from exc
    try:
        return for_role(role)
    except Exception as exc:  # noqa: BLE001 - provider/env errors at call time
        raise ResearchUnavailableError(
            f"Could not resolve role '{role}': {exc}"
        ) from exc


def _build_messages(
    query: str, context: str, system: Optional[str]
) -> list[dict[str, str]]:
    """Compose chat messages for a research turn."""
    messages: list[dict[str, str]] = [
        {"role": "system", "content": system or DEFAULT_SYSTEM_PROMPT}
    ]
    user = query if not context else f"Context:\n{context}\n\nQuestion:\n{query}"
    messages.append({"role": "user", "content": user})
    return messages


class GeminiResearcher:
    """Reasoning-research helper bound to a router role.

    Args:
        role: Router role to use. Defaults to ``"research"``.
        system: Optional system-prompt override.
    """

    def __init__(
        self, role: str = "research", system: Optional[str] = None
    ) -> None:
        self.role = role
        self.system = system or DEFAULT_SYSTEM_PROMPT

    @property
    def available(self) -> bool:
        """Return ``True`` if the router + role can be resolved right now."""
        try:
            _load_role(self.role)
            return True
        except ResearchUnavailableError:
            return False
        except Exception:  # noqa: BLE001 - never let a probe raise
            return False

    def research(self, query: str, context: str = "") -> str:
        """Run a single research turn and return the answer text.

        Args:
            query: The research question.
            context: Optional supporting context to ground the answer.

        Returns:
            The model's answer as a plain string.

        Raises:
            ResearchUnavailableError: If the router/role cannot be used.
        """
        llm = _load_role(self.role)
        messages = _build_messages(query, context, self.system)
        try:
            result = llm.chat(messages)
        except Exception as exc:  # noqa: BLE001 - router/provider/network errors
            raise ResearchUnavailableError(
                f"Research call failed for role '{self.role}': {exc}"
            ) from exc
        return _coerce_text(result)


def _coerce_text(result: Any) -> str:
    """Best-effort extraction of text from a router ``chat`` return value.

    Supports plain strings and common OpenAI-style response shapes so this keeps
    working regardless of the exact router return contract.
    """
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        choices = result.get("choices")
        if choices:
            message = choices[0].get("message") or {}
            content = message.get("content")
            if isinstance(content, str):
                return content
        for key in ("content", "text", "output"):
            value = result.get(key)
            if isinstance(value, str):
                return value
    return str(result)


def research(query: str, context: str = "") -> str:
    """Module-level convenience wrapper around :class:`GeminiResearcher`."""
    return GeminiResearcher().research(query, context)


if __name__ == "__main__":  # pragma: no cover - manual smoke
    r = GeminiResearcher()
    print(f"Research role available: {r.available}")
