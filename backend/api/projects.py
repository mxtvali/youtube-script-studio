"""Project CRUD routes.

Thin HTTP layer over :mod:`backend.db.repository`. Create / list / read use the
repository helpers directly; update and delete operate on the SQLModel session
(the repository intentionally keeps a minimal surface). Every handler is fully
synchronous and offline-safe.
"""

from __future__ import annotations

from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session

from backend.db import (
    ProjectStatus,
    create_project,
    get_project,
    get_session,
    list_projects,
)

from .schemas import ProjectIn, ProjectOut, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project_endpoint(
    body: ProjectIn, session: Session = Depends(get_session)
) -> ProjectOut:
    """Create a new project."""
    project = create_project(
        session,
        title=body.title,
        niche=body.niche,
        notes=body.notes,
        status=body.status or ProjectStatus.idea,
    )
    return project


@router.get("", response_model=List[ProjectOut])
def list_projects_endpoint(
    session: Session = Depends(get_session),
) -> List[ProjectOut]:
    """List all projects, newest first."""
    return list_projects(session)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project_endpoint(
    project_id: int, session: Session = Depends(get_session)
) -> ProjectOut:
    """Fetch a single project by id."""
    project = get_project(session, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project_endpoint(
    project_id: int,
    body: ProjectUpdate,
    session: Session = Depends(get_session),
) -> ProjectOut:
    """Apply a partial update to a project."""
    project = get_project(session, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    updates = body.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        setattr(project, field_name, value)
    project.updated_at = datetime.utcnow()
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project_endpoint(
    project_id: int, session: Session = Depends(get_session)
) -> Response:
    """Delete a project.

    Returns a bare 204 response. We intentionally return a Starlette
    ``Response`` (and avoid a ``-> None`` annotation) so FastAPI does not try to
    build a response body for a no-content status code.
    """
    project = get_project(session, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    session.delete(project)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
