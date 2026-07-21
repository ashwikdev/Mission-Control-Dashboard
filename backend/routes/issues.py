from __future__ import annotations

import math
import logging
from datetime import date
from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, Query

from ..config import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from ..database import get_connection
from ..errors import ApiError
from ..query_helpers import (
    SORT_SQL,
    CompletionFilter,
    EnvironmentFilter,
    PresenceFilter,
    SortFilter,
    build_issue_conditions,
)
from ..response_mappers import iso_or_none, location_object
from ..route_support import database_error, resolve_project_id
from ..repositories.ai_analysis_repository import empty_summary, summaries_for_issues

router = APIRouter(prefix="/api", tags=["issues"])
logger = logging.getLogger("crd_api.issues")

@router.get("/issues")
def get_issues(
    project_id: UUID | None = None,
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    environment: EnvironmentFilter | None = None,
    raw_status: str | None = Query(default=None, alias="status"),
    rca: PresenceFilter | None = None,
    ca: PresenceFilter | None = None,
    pa: PresenceFilter | None = None,
    completion: CompletionFilter | None = None,
    search: str | None = None,
    folder_id: str | None = None,
    list_id: str | None = None,
    include_subtasks: bool = False,
    sort: SortFilter = "-created_at",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
) -> dict[str, Any]:
    resolved_project_id = resolve_project_id(project_id)
    conditions, params = build_issue_conditions(
        project_id=resolved_project_id,
        from_date=from_date,
        to_date=to_date,
        environment=environment,
        raw_status=raw_status,
        rca=rca,
        ca=ca,
        pa=pa,
        completion=completion,
        search=search,
        folder_id=folder_id,
        list_id=list_id,
        include_subtasks=include_subtasks,
    )
    where_clause = " AND ".join(conditions)
    offset = (page - 1) * page_size
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT COUNT(*) AS total_items FROM issues AS i WHERE {where_clause}",
                    params,
                )
                total_items = int((cursor.fetchone() or {}).get("total_items") or 0)
                cursor.execute(
                    f"""
                    SELECT
                        i.project_id, i.task_id, i.custom_id, i.title,
                        i.clickup_url AS url, i.environment,
                        i.raw_status AS status, i.created_at AS date_created_utc,
                        i.is_subtask, i.parent_task_id,
                        i.rca_present, i.ca_present, i.pa_present,
                        i.ai_source_hash,
                        primary_location.folder_id, primary_location.folder_name,
                        COALESCE(primary_location.list_id, i.home_list_id) AS list_id,
                        COALESCE(primary_location.list_name, i.home_list_name, 'Unknown List') AS list_name
                    FROM issues AS i
                    LEFT JOIN LATERAL (
                        SELECT il.folder_id, il.folder_name, il.list_id, il.list_name
                        FROM issue_locations AS il
                        WHERE il.project_id = i.project_id AND il.task_id = i.task_id
                        ORDER BY il.is_home_location DESC, il.folder_name NULLS LAST, il.list_name
                        LIMIT 1
                    ) AS primary_location ON TRUE
                    WHERE {where_clause}
                    ORDER BY {SORT_SQL[sort]}
                    LIMIT %s OFFSET %s
                    """,
                    [*params, page_size, offset],
                )
                rows = cursor.fetchall()
    except psycopg.Error as error:
        raise database_error(error) from error

    source_hashes = {row["task_id"]: row.get("ai_source_hash") for row in rows}
    try:
        ai_summaries = summaries_for_issues(resolved_project_id, source_hashes)
    except psycopg.Error:
        logger.warning("AI summary database is unavailable", exc_info=True)
        ai_summaries = {task_id: empty_summary("unavailable") for task_id in source_hashes}

    items = [
        {
            "project_id": str(row["project_id"]),
            "task_id": row["task_id"],
            "custom_id": row["custom_id"],
            "title": row["title"],
            "url": row["url"],
            "environment": row["environment"],
            "status": row["status"],
            "date_created_utc": iso_or_none(row["date_created_utc"]),
            "is_subtask": bool(row["is_subtask"]),
            "parent_task_id": row["parent_task_id"],
            "location": location_object(dict(row)),
            "rca": {"present": bool(row["rca_present"])},
            "ca": {"present": bool(row["ca_present"])},
            "pa": {"present": bool(row["pa_present"])},
            "ai": ai_summaries.get(row["task_id"], empty_summary()),
        }
        for row in rows
    ]
    return {
        "items": items,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_items": total_items,
            "total_pages": math.ceil(total_items / page_size) if total_items else 0,
        },
        "applied_filters": {
            "project_id": str(resolved_project_id),
            "from": iso_or_none(from_date),
            "to": iso_or_none(to_date),
            "environment": environment,
            "status": raw_status.strip() if raw_status else None,
            "rca": rca,
            "ca": ca,
            "pa": pa,
            "completion": completion,
            "search": search.strip() if search else None,
            "folder_id": folder_id,
            "list_id": list_id,
            "include_subtasks": include_subtasks,
            "sort": sort,
        },
    }


@router.get("/issues/{task_id}")
def get_issue_detail(task_id: str, project_id: UUID | None = None) -> dict[str, Any]:
    """Return a stable, project-scoped issue-detail response."""
    resolved_project_id = resolve_project_id(project_id)

    issue_query = """
        SELECT i.*, p.name AS project_name
        FROM issues AS i
        JOIN projects AS p ON p.project_id = i.project_id
        WHERE i.project_id = %s
          AND i.task_id = %s
          AND i.is_reportable = TRUE
        LIMIT 1
    """

    locations_query = """
        SELECT
            folder_id,
            folder_name,
            list_id,
            list_name,
            is_home_location AS is_primary
        FROM issue_locations
        WHERE project_id = %s
          AND task_id = %s
        ORDER BY
            is_home_location DESC,
            folder_name NULLS LAST,
            list_name,
            list_id
    """

    related_issue_query = """
        SELECT
            project_id,
            task_id,
            custom_id,
            title,
            clickup_url,
            environment,
            raw_status,
            created_at,
            home_list_id,
            home_list_name,
            is_subtask,
            parent_task_id,
            rca_present,
            ca_present,
            pa_present
        FROM issues
        WHERE project_id = %s
          AND task_id = %s
          AND is_reportable = TRUE
        LIMIT 1
    """

    subtasks_query = """
        SELECT
            project_id,
            task_id,
            custom_id,
            title,
            clickup_url,
            environment,
            raw_status,
            created_at,
            home_list_id,
            home_list_name,
            is_subtask,
            parent_task_id,
            rca_present,
            ca_present,
            pa_present
        FROM issues
        WHERE project_id = %s
          AND parent_task_id = %s
          AND is_reportable = TRUE
        ORDER BY created_at ASC NULLS LAST, task_id ASC
    """

    def related_issue(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {
            "project_id": str(row["project_id"]),
            "task_id": row["task_id"],
            "custom_id": row["custom_id"],
            "title": row["title"] or "Untitled issue",
            "url": row["clickup_url"],
            "environment": row["environment"] or "unknown",
            "status": row["raw_status"],
            "location": {
                "folder_id": None,
                "folder_name": None,
                "list_id": row["home_list_id"],
                "list_name": row["home_list_name"] or "Unknown List",
            },
            "date_created_utc": iso_or_none(row["created_at"]),
            "is_subtask": bool(row["is_subtask"]),
            "parent_task_id": row["parent_task_id"],
            "rca": {"present": bool(row["rca_present"])},
            "ca": {"present": bool(row["ca_present"])},
            "pa": {"present": bool(row["pa_present"])},
        }

    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(issue_query, (resolved_project_id, task_id))
                issue = cursor.fetchone()
                if not issue:
                    raise ApiError(
                        "ISSUE_NOT_FOUND",
                        "Issue not found in this project.",
                        404,
                    )

                cursor.execute(
                    locations_query,
                    (resolved_project_id, task_id),
                )
                locations = [dict(row) for row in cursor.fetchall()]

                parent = None
                if issue["parent_task_id"]:
                    cursor.execute(
                        related_issue_query,
                        (resolved_project_id, issue["parent_task_id"]),
                    )
                    parent = related_issue(cursor.fetchone())

                cursor.execute(
                    subtasks_query,
                    (resolved_project_id, task_id),
                )
                subtasks = [
                    item
                    for item in (
                        related_issue(dict(row))
                        for row in cursor.fetchall()
                    )
                    if item is not None
                ]
    except ApiError:
        raise
    except psycopg.Error as error:
        raise database_error(error) from error

    primary = locations[0] if locations else {
        "folder_id": None,
        "folder_name": None,
        "list_id": issue["home_list_id"],
        "list_name": issue["home_list_name"] or "Unknown List",
        "is_primary": True,
    }

    stable_locations = [
        {
            "folder_id": row.get("folder_id"),
            "folder_name": row.get("folder_name"),
            "list_id": row.get("list_id"),
            "list_name": row.get("list_name") or "Unknown List",
            "is_primary": bool(row.get("is_primary")),
        }
        for row in locations
    ]

    return {
        "project": {
            "project_id": str(issue["project_id"]),
            "name": issue["project_name"] or "Unnamed project",
        },
        "project_id": str(issue["project_id"]),
        "task_id": issue["task_id"],
        "custom_id": issue["custom_id"],
        "title": issue["title"] or "Untitled issue",
        "url": issue["clickup_url"],
        "environment": issue["environment"] or "unknown",
        "status": issue["raw_status"],
        "status_meta": {
            "name": issue["raw_status"],
            "category": issue["status_category"],
            "color": issue["status_color"],
        },
        "date_created_utc": iso_or_none(issue["created_at"]),
        "date_updated_utc": iso_or_none(issue["updated_at"]),
        "date_closed_utc": iso_or_none(issue["closed_at"]),
        "is_subtask": bool(issue["is_subtask"]),
        "parent_task_id": issue["parent_task_id"],
        "parent": parent,
        "subtasks": subtasks,
        "home_list": {
            "id": issue["home_list_id"],
            "name": issue["home_list_name"],
        },
        "location": location_object(primary),
        "locations": stable_locations,
        "seen_in_lists": stable_locations,
        "rca": {
            "present": bool(issue["rca_present"]),
            "value": issue["rca_text"] if issue["rca_present"] else None,
        },
        "ca": {
            "present": bool(issue["ca_present"]),
            "value": issue["ca_text"] if issue["ca_present"] else None,
        },
        "pa": {
            "present": bool(issue["pa_present"]),
            "value": issue["pa_text"] if issue["pa_present"] else None,
        },
        "last_synchronized_at": iso_or_none(issue["last_seen_at"]),
    }


