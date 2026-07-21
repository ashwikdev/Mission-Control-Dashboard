"""Project locking and synchronization lifecycle persistence."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg

from backend.clickup_service import Scope

from .config import LOGGER


def acquire_project_lock(connection: psycopg.Connection[Any], project_id: UUID) -> bool:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_try_advisory_lock(hashtext(%s)) AS acquired",
            (str(project_id),),
        )
        row = cursor.fetchone() or {}
    return bool(row.get("acquired"))


def release_project_lock(connection: psycopg.Connection[Any], project_id: UUID) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_unlock(hashtext(%s))", (str(project_id),))


def load_project(connection: psycopg.Connection[Any], project_id: UUID) -> dict[str, Any]:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT * FROM projects WHERE project_id = %s AND is_active = TRUE",
            (project_id,),
        )
        row = cursor.fetchone()
    if row is None:
        raise RuntimeError("Project was not found or is inactive.")
    return dict(row)


def project_scope(project: dict[str, Any]) -> Scope:
    return Scope(
        scope_type=project["scope_type"],
        clickup_id=project["clickup_id"],
        name=project["name"],
        workspace_id=project.get("workspace_id"),
        workspace_name=project.get("workspace_name"),
        space_id=project.get("space_id"),
        space_name=project.get("space_name"),
        folder_id=project.get("folder_id"),
        folder_name=project.get("folder_name"),
        list_id=project.get("list_id"),
        list_name=project.get("list_name"),
    )


def start_sync_run(
    connection: psycopg.Connection[Any],
    project: dict[str, Any],
    started_at: datetime,
) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO sync_runs (
                project_id, started_at, status, scope_type, scope_clickup_id
            ) VALUES (%s, %s, 'running', %s, %s)
            RETURNING id
            """,
            (
                project["project_id"],
                started_at,
                project["scope_type"],
                project["clickup_id"],
            ),
        )
        row = cursor.fetchone()
        cursor.execute(
            """
            UPDATE projects
            SET status = 'syncing', last_sync_status = 'running',
                last_sync_error = NULL, updated_at = NOW()
            WHERE project_id = %s
            """,
            (project["project_id"],),
        )
    connection.commit()
    if not row:
        raise RuntimeError("Could not create sync run.")
    return int(row["id"])


def finish_success(
    connection: psycopg.Connection[Any],
    project: dict[str, Any],
    sync_run_id: int,
    records: list[dict[str, Any]],
    occurrences: int,
    expected_lists: int,
    failed_lists: list[dict[str, Any]],
    counts: Counter[str],
    now: datetime,
    warnings: list[str],
) -> str:
    partial = bool(failed_lists)
    sync_status = "partial" if partial else "success"
    project_status = "warning" if partial or warnings else "ready"
    prod_count = sum(1 for item in records if item["environment"] == "production" and not item["is_subtask"])
    uat_count = sum(1 for item in records if item["environment"] == "uat" and not item["is_subtask"])
    subtask_count = sum(1 for item in records if item["is_subtask"])
    error_message = (
        f"{len(failed_lists)} List(s) failed; previous missing records were preserved."
        if partial
        else None
    )
    with connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE sync_runs
            SET completed_at = %s, status = %s,
                lists_scanned = %s, expected_lists = %s, failed_lists = %s,
                partial_sync = %s, task_occurrences_scanned = %s,
                unique_tasks_scanned = %s, issues_found = %s,
                inserted_count = %s, updated_count = %s, unchanged_count = %s,
                deactivated_count = %s, production_issues_found = %s,
                uat_issues_found = %s, stored_subtasks = %s,
                error_message = %s
            WHERE id = %s AND project_id = %s
            """,
            (
                now,
                sync_status,
                expected_lists - len(failed_lists),
                expected_lists,
                len(failed_lists),
                partial,
                occurrences,
                len(records),
                len(records),
                counts["inserted"],
                counts["updated"],
                counts["unchanged"],
                counts["deactivated"],
                prod_count,
                uat_count,
                subtask_count,
                error_message,
                sync_run_id,
                project["project_id"],
            ),
        )
        cursor.execute(
            """
            UPDATE projects
            SET status = %s,
                last_successful_sync_at = CASE WHEN %s = 'success' THEN %s ELSE last_successful_sync_at END,
                last_sync_status = %s,
                last_sync_error = %s,
                updated_at = NOW()
            WHERE project_id = %s
            """,
            (
                project_status,
                sync_status,
                now,
                sync_status,
                error_message,
                project["project_id"],
            ),
        )
    connection.commit()
    return sync_status


def finish_failure(
    connection: psycopg.Connection[Any],
    project_id: UUID,
    sync_run_id: int | None,
    error: Exception,
) -> None:
    safe_message = "Synchronization failed. Check server logs."
    try:
        connection.rollback()
        with connection.cursor() as cursor:
            if sync_run_id is not None:
                cursor.execute(
                    """
                    UPDATE sync_runs
                    SET completed_at = NOW(), status = 'failed',
                        error_code = 'INTERNAL_ERROR', error_message = %s
                    WHERE id = %s AND project_id = %s
                    """,
                    (safe_message, sync_run_id, project_id),
                )
            cursor.execute(
                """
                UPDATE projects
                SET status = 'failed', last_sync_status = 'failed',
                    last_sync_error = %s, updated_at = NOW()
                WHERE project_id = %s
                """,
                (safe_message, project_id),
            )
        connection.commit()
    except Exception:
        LOGGER.exception("Could not persist failed sync status")
    LOGGER.exception("Synchronization failed: %s", error)

