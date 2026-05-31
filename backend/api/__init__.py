"""API package: aggregates every feature router into one ``api_router``.

``backend.app`` calls :func:`register_routers` during startup. Each sub-router is
mounted defensively so that one feature failing to import (e.g. an optional
dependency) cannot take down the whole API surface.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, FastAPI

logger = logging.getLogger("yss.api")

# Sub-router modules in mount order. Each exposes a module-level ``router``.
_ROUTER_MODULES: tuple[str, ...] = (
    "backend.api.projects",
    "backend.api.ideas",
    "backend.api.dna",
    "backend.api.research",
    "backend.api.analysis",
    "backend.api.competitors",
    "backend.api.scripts",
    "backend.api.settings",
)


def _build_router() -> APIRouter:
    """Assemble the aggregate router, skipping any module that fails to import."""
    router = APIRouter()
    for module_path in _ROUTER_MODULES:
        try:
            module = __import__(module_path, fromlist=["router"])
            sub_router = getattr(module, "router")
        except Exception:  # pragma: no cover - defensive boot guard
            logger.exception("Failed to mount router from %s", module_path)
            continue
        router.include_router(sub_router)
    return router


api_router = _build_router()


def register_routers(app: FastAPI) -> None:
    """Mount the aggregate API router onto ``app``."""
    app.include_router(api_router)


__all__ = ["api_router", "register_routers"]
