"""AI result retrieval and asynchronous analysis requests."""

from __future__ import annotations

from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, status

from ..errors import ApiError
from ..repositories.ai_analysis_repository import create_job, latest_result, run_status
from ..repositories.issue_analysis_repository import get_issue_analysis_context

router = APIRouter(prefix="/api", tags=["ai-analysis"])


def _source_context(project_id: UUID, task_id: str):
    source = get_issue_analysis_context(project_id, task_id)
    if source is None:
        raise ApiError("AI_SOURCE_ISSUE_NOT_FOUND", "The source issue is unavailable for analysis.", 404)
    return source


@router.get("/projects/{project_id}/issues/{task_id}/ai")
def get_latest_ai_result(project_id: UUID, task_id: str):
    _, source_hash = _source_context(project_id, task_id)
    try:
        return latest_result(project_id, task_id, source_hash)
    except psycopg.Error as error:
        raise ApiError("AI_DATABASE_UNAVAILABLE", "AI analysis data is temporarily unavailable.", 503) from error


@router.post(
    "/projects/{project_id}/issues/{task_id}/ai-runs",
    status_code=status.HTTP_202_ACCEPTED,
)
def request_ai_run(project_id: UUID, task_id: str):
    _, source_hash = _source_context(project_id, task_id)
    try:
        return create_job(project_id, task_id, source_hash, f"manual:{uuid4()}")
    except psycopg.Error as error:
        raise ApiError("AI_DATABASE_UNAVAILABLE", "The analysis request could not be queued.", 503) from error


@router.get("/ai-runs/{run_id}")
def get_ai_run(run_id: UUID):
    try:
        result = run_status(run_id)
    except psycopg.Error as error:
        raise ApiError("AI_DATABASE_UNAVAILABLE", "AI run status is temporarily unavailable.", 503) from error
    if result is None:
        raise ApiError("AI_RUN_NOT_FOUND", "AI analysis run was not found.", 404)
    return result
