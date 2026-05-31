"""FastAPI application entrypoint for YouTube Script Studio.

Boots with no external services: database init and API routers are wired up
defensively so the app still starts even when those packages/modules are not
yet present (other build agents add them).

Run locally::

    uvicorn backend.app:app --reload
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import get_settings

logger = logging.getLogger("yss")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialise the database on startup, guarded so the app always boots."""
    try:
        from backend.db import init_db  # type: ignore import-not-found

        init_db()
        logger.info("Database initialised.")
    except ImportError:
        logger.warning("backend.db.init_db not available yet; skipping DB init.")
    except Exception:  # pragma: no cover - defensive boot
        logger.exception("Database initialisation failed; continuing without it.")
    yield


def create_app() -> FastAPI:
    """Application factory: builds and configures the FastAPI instance."""
    settings = get_settings()
    application = FastAPI(title="YouTube Script Studio", lifespan=lifespan)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health")
    def health() -> dict[str, str]:
        """Liveness probe."""
        return {"status": "ok"}

    # Wire up feature routers if the api package is present. Guarded so the app
    # boots even before other agents add backend/api.
    try:
        from backend.api import register_routers  # type: ignore import-not-found

        register_routers(application)
        logger.info("API routers registered.")
    except ImportError:
        logger.warning("backend.api not available yet; serving /health only.")
    except Exception:  # pragma: no cover - defensive boot
        logger.exception("Failed to register API routers; continuing.")

    return application


app = create_app()


if __name__ == "__main__":  # pragma: no cover - manual run
    import uvicorn

    _settings = get_settings()
    uvicorn.run("backend.app:app", host=_settings.HOST, port=_settings.PORT, reload=True)
