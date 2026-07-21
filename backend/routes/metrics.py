from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, Query

from ..config import REPORTING_TIMEZONE
from ..database import get_connection
from ..query_helpers import append_date_conditions, require_valid_date_range
from ..response_mappers import (
    empty_metrics,
    format_period_label,
    iso_or_none,
    json_list,
    metrics_from_row,
)
from ..route_support import database_error, resolve_project_id

router = APIRouter(prefix="/api", tags=["metrics"])


@router.get("/projects/metrics")
def portfolio_metrics(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
) -> dict[str, Any]:
    require_valid_date_range(from_date, to_date)
    issue_conditions = ["i.is_reportable = TRUE", "i.is_subtask = FALSE"]
    params: list[Any] = []
    append_date_conditions(issue_conditions, params, from_date, to_date)
    issue_where = " AND ".join(issue_conditions)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        project_id, clickup_id, name, scope_type, status,
                        last_successful_sync_at, warnings
                    FROM projects
                    WHERE is_active = TRUE
                    ORDER BY name, created_at
                    """
                )
                project_rows = cursor.fetchall()
                cursor.execute(
                    f"""
                    SELECT
                        i.project_id,
                        i.environment,
                        COUNT(*) AS total,
                        COUNT(*) FILTER (WHERE i.rca_present) AS rca_present,
                        COUNT(*) FILTER (WHERE i.ca_present) AS ca_present,
                        COUNT(*) FILTER (WHERE i.pa_present) AS pa_present,
                        COUNT(*) FILTER (
                            WHERE i.rca_present AND i.ca_present AND i.pa_present
                        ) AS all_three_present
                    FROM issues AS i
                    JOIN projects AS p ON p.project_id = i.project_id
                    WHERE p.is_active = TRUE AND {issue_where}
                    GROUP BY i.project_id, i.environment
                    """,
                    params,
                )
                metric_rows = cursor.fetchall()
    except psycopg.Error as error:
        raise database_error(error) from error

    grouped: dict[str, dict[str, Any]] = {}
    for row in project_rows:
        key = str(row["project_id"])
        grouped[key] = {
            "project_id": key,
            "clickup_id": str(row["clickup_id"] or ""),
            "name": row["name"] or "Unnamed Project",
            "scope_type": row["scope_type"] or "unknown",
            "status": row["status"] or "unknown",
            "warnings": json_list(row["warnings"]),
            "production": empty_metrics(),
            "uat": empty_metrics(),
            "last_successful_sync_at": iso_or_none(
                row["last_successful_sync_at"]
            ),
        }
    for row in metric_rows:
        key = str(row["project_id"])
        if key in grouped and row["environment"] in {"production", "uat"}:
            grouped[key][row["environment"]] = metrics_from_row(dict(row))

    return {
        "period": {
            "from": iso_or_none(from_date),
            "to": iso_or_none(to_date),
            "timezone": REPORTING_TIMEZONE,
            "basis": "created_at",
            "label": format_period_label(from_date, to_date),
        },
        "projects": list(grouped.values()),
    }


@router.get("/metrics")
def get_metrics(
    project_id: UUID | None = None,
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    include_subtasks: bool = False,
) -> dict[str, Any]:
    resolved_project_id = resolve_project_id(project_id)
    require_valid_date_range(from_date, to_date)
    conditions = ["i.project_id = %s", "i.is_reportable = TRUE"]
    params: list[Any] = [resolved_project_id]
    if not include_subtasks:
        conditions.append("i.is_subtask = FALSE")
    append_date_conditions(conditions, params, from_date, to_date)
    where_clause = " AND ".join(conditions)
    metrics = {"production": empty_metrics(), "uat": empty_metrics()}

    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT project_id, name, last_successful_sync_at "
                    "FROM projects WHERE project_id = %s",
                    (resolved_project_id,),
                )
                project = cursor.fetchone()
                cursor.execute(
                    f"""
                    SELECT
                        COALESCE(i.environment, 'unknown') AS environment,
                        COUNT(*) AS total,
                        COUNT(*) FILTER (WHERE i.rca_present) AS rca_present,
                        COUNT(*) FILTER (WHERE i.ca_present) AS ca_present,
                        COUNT(*) FILTER (WHERE i.pa_present) AS pa_present,
                        COUNT(*) FILTER (
                            WHERE i.rca_present AND i.ca_present AND i.pa_present
                        ) AS all_three_present
                    FROM issues AS i
                    WHERE {where_clause}
                    GROUP BY COALESCE(i.environment, 'unknown')
                    """,
                    params,
                )
                rows = cursor.fetchall()
        for row in rows:
            if row["environment"] in metrics:
                metrics[row["environment"]] = metrics_from_row(dict(row))
        return {
            "project": {
                "project_id": str(project["project_id"]),
                "name": project["name"],
            },
            "period": {
                "from": iso_or_none(from_date),
                "to": iso_or_none(to_date),
                "timezone": REPORTING_TIMEZONE,
                "basis": "created_at",
                "label": format_period_label(from_date, to_date),
            },
            "metrics": metrics,
            "last_refreshed_at": iso_or_none(project["last_successful_sync_at"]),
        }
    except psycopg.Error as error:
        raise database_error(error) from error
