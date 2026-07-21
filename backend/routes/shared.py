from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import psycopg
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..config import REPORTING_TIMEZONE
from ..database import get_connection
from ..response_mappers import iso_or_none
from ..route_support import database_error
from ..sync_service import refresh_enabled

router = APIRouter(prefix="/api", tags=["shared"])
logger = logging.getLogger("crd_api")


@router.get("/health")
def health() -> Any:
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 AS database_check")
                cursor.fetchone()
        return {
            "status": "healthy",
            "backend": "connected",
            "database": "connected",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception:
        logger.exception("Health check failed")
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "backend": "connected",
                "database": "disconnected",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )


@router.get("/meta")
def get_meta() -> dict[str, Any]:
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT
                        COUNT(*) FILTER (WHERE i.is_reportable = TRUE) AS loaded_issue_count,
                        MIN((i.created_at AT TIME ZONE '{REPORTING_TIMEZONE}')::date)
                            FILTER (WHERE i.is_reportable = TRUE) AS available_from,
                        MAX((i.created_at AT TIME ZONE '{REPORTING_TIMEZONE}')::date)
                            FILTER (WHERE i.is_reportable = TRUE) AS available_to
                    FROM issues AS i
                    JOIN projects AS p ON p.project_id = i.project_id
                    WHERE p.is_active = TRUE
                    """
                )
                summary = cursor.fetchone() or {}
                cursor.execute(
                    """
                    SELECT DISTINCT i.raw_status
                    FROM issues AS i
                    JOIN projects AS p ON p.project_id = i.project_id
                    WHERE p.is_active = TRUE
                      AND i.is_reportable = TRUE
                      AND i.raw_status IS NOT NULL
                      AND BTRIM(i.raw_status) <> ''
                    ORDER BY i.raw_status
                    """
                )
                statuses = [row["raw_status"] for row in cursor.fetchall()]
                cursor.execute(
                    """
                    SELECT DISTINCT
                        il.project_id, il.folder_id, il.folder_name,
                        il.list_id, il.list_name
                    FROM issue_locations AS il
                    JOIN issues AS i
                      ON i.project_id = il.project_id AND i.task_id = il.task_id
                    JOIN projects AS p ON p.project_id = i.project_id
                    WHERE p.is_active = TRUE AND i.is_reportable = TRUE
                    ORDER BY il.project_id, il.folder_name NULLS LAST, il.list_name
                    """
                )
                locations = [
                    {**dict(row), "project_id": str(row["project_id"])}
                    for row in cursor.fetchall()
                ]
                cursor.execute(
                    """
                    SELECT MAX(last_successful_sync_at) AS last_sync,
                           COUNT(*) FILTER (WHERE is_active = TRUE) AS project_count
                    FROM projects
                    """
                )
                projects = cursor.fetchone() or {}

        warnings: list[str] = []
        if int(summary.get("loaded_issue_count") or 0) == 0:
            warnings.append("No reportable issues are currently loaded.")
        if int(projects.get("project_count") or 0) == 0:
            warnings.append("No projects have been onboarded.")

        return {
            "source": {
                "source": "postgresql",
                "loaded_issue_count": int(summary.get("loaded_issue_count") or 0),
            },
            "refresh": {"enabled": refresh_enabled()},
            "warnings": warnings,
            "data_capabilities": {
                "environment": True,
                "updated_at": True,
                "closed_at": True,
                "subtasks": True,
                "locations": True,
                "projects": True,
            },
            "available_date_range": {
                "from": iso_or_none(summary.get("available_from")),
                "to": iso_or_none(summary.get("available_to")),
            },
            "last_successful_sync": iso_or_none(projects.get("last_sync")),
            "timezone": REPORTING_TIMEZONE,
            "week_starts_on": "monday",
            "statuses": statuses,
            "environments": ["production", "uat"],
            "locations": locations,
        }
    except psycopg.Error as error:
        raise database_error(error) from error
