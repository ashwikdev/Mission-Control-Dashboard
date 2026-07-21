from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, status

from ..route_support import resolve_project_id
from ..sync_service import get_state, start_refresh

router = APIRouter(prefix="/api", tags=["refresh"])


@router.post(
    "/projects/{project_id}/refresh", status_code=status.HTTP_202_ACCEPTED
)
def refresh_project(project_id: UUID) -> dict[str, Any]:
    resolve_project_id(project_id)
    return start_refresh(project_id)


@router.get("/projects/{project_id}/refresh/status")
def project_refresh_status(project_id: UUID) -> dict[str, Any]:
    resolve_project_id(project_id)
    return get_state(str(project_id))


# Version 3 compatibility aliases. These work only when one project is active.
@router.post("/refresh", status_code=status.HTTP_202_ACCEPTED)
def refresh_single_project() -> dict[str, Any]:
    return start_refresh(resolve_project_id(None))


@router.get("/refresh/status")
def single_project_refresh_status() -> dict[str, Any]:
    return get_state(str(resolve_project_id(None)))
