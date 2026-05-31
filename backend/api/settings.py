"""Settings / router-configuration routes.

``GET /settings`` returns the effective router configuration (API keys masked).
``PUT /settings`` persists changes to the ``Setting`` table and applies them
live to the LLM router. ``POST /settings/test`` pings a role (or explicit model
ref) and reports reachability + latency so the user can tune models from the
website instead of editing ``.env``.

Settings are stored as flat keys that mirror the router/env contract:
``DEFAULT_PROVIDER``, ``DEFAULT_MODEL``, ``MODEL_<ROLE>``,
``PROVIDER_<NAME>_BASE_URL``, ``PROVIDER_<NAME>_API_KEY``.
"""

from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Depends
from sqlmodel import Session

from backend.db import get_session
from backend.llm.router import ROLES

from .schemas import (
    RoleTestRequest,
    RoleTestResult,
    SettingsPayload,
    SettingsView,
)

router = APIRouter(prefix="/settings", tags=["settings"])


def _flatten(payload: SettingsPayload) -> Dict[str, str]:
    """Flatten a structured settings payload into the flat key/value contract."""
    flat: Dict[str, str] = {}
    if payload.default_provider is not None:
        flat["DEFAULT_PROVIDER"] = payload.default_provider.strip()
    if payload.default_model is not None:
        flat["DEFAULT_MODEL"] = payload.default_model.strip()
    for role, ref in (payload.roles or {}).items():
        flat[f"MODEL_{role.strip().upper()}"] = (ref or "").strip()
    for name, cfg in (payload.providers or {}).items():
        upper = name.strip().upper()
        if cfg.base_url is not None:
            flat[f"PROVIDER_{upper}_BASE_URL"] = cfg.base_url.strip()
        if cfg.api_key is not None:
            flat[f"PROVIDER_{upper}_API_KEY"] = cfg.api_key.strip()
    return flat


def _build_view(flat: Dict[str, str]) -> SettingsView:
    """Reconstruct the structured, key-masked settings view from flat keys."""
    from .schemas import ProviderView

    roles: Dict[str, str] = {}
    for role in ROLES:
        value = flat.get(f"MODEL_{role.upper()}")
        if value:
            roles[role] = value

    providers: Dict[str, Dict[str, object]] = {}
    for key, value in flat.items():
        if key.startswith("PROVIDER_") and key.endswith("_BASE_URL"):
            name = key[len("PROVIDER_") : -len("_BASE_URL")].lower()
            providers.setdefault(name, {})["base_url"] = value or None
        elif key.startswith("PROVIDER_") and key.endswith("_API_KEY"):
            name = key[len("PROVIDER_") : -len("_API_KEY")].lower()
            providers.setdefault(name, {})["has_key"] = bool(value)

    provider_views = {
        name: ProviderView(
            base_url=data.get("base_url"),
            has_key=bool(data.get("has_key", False)),
        )
        for name, data in providers.items()
    }
    return SettingsView(
        default_provider=flat.get("DEFAULT_PROVIDER"),
        default_model=flat.get("DEFAULT_MODEL"),
        roles=roles,
        providers=provider_views,
        available_roles=list(ROLES),
    )


@router.get("", response_model=SettingsView)
def get_settings(session: Session = Depends(get_session)) -> SettingsView:
    """Return the effective router configuration (API keys masked)."""
    from backend.db import get_all_settings

    return _build_view(get_all_settings(session))


@router.put("", response_model=SettingsView)
def put_settings(
    payload: SettingsPayload, session: Session = Depends(get_session)
) -> SettingsView:
    """Persist settings, apply them live to the router, and echo the new view."""
    from backend.db import get_all_settings, set_settings
    from backend.llm.router import set_runtime_config

    flat = _flatten(payload)
    set_settings(session, flat)
    merged = get_all_settings(session)
    set_runtime_config(merged)
    return _build_view(merged)


@router.post("/test", response_model=RoleTestResult)
def test_settings(body: RoleTestRequest) -> RoleTestResult:
    """Ping a role (or explicit model ref) and report reachability + latency."""
    from backend.llm.router import test_role

    return RoleTestResult(**test_role(body.role, body.model_ref))
