"""LLM routing package.

Exposes the multi-provider, OpenAI-compatible router used by every role in the
script pipeline.

Usage::

    from backend.llm import LLM, for_role

    llm = for_role("writer")
    text = llm.chat([{"role": "user", "content": "Hi"}])
"""

from __future__ import annotations

from .router import LLM, for_role

__all__ = ["LLM", "for_role"]
