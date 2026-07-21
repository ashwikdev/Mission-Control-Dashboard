"""Issue, location, and change-snapshot persistence."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg


def existing_issue_count(connection: psycopg.Connection[Any], project_id: UUID) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) AS total FROM issues WHERE project_id = %s AND is_reportable = TRUE",
            (project_id,),
        )
        row = cursor.fetchone() or {}
    return int(row.get("total") or 0)


def upsert_issue(
    cursor: Any,
    project: dict[str, Any],
    record: dict[str, Any],
    now: datetime,
) -> str:
    cursor.execute(
        "SELECT record_hash, ai_source_hash FROM issues WHERE project_id = %s AND task_id = %s",
        (project["project_id"], record["task_id"]),
    )
    existing = cursor.fetchone()
    change = "inserted" if not existing else (
        "unchanged" if existing["record_hash"] == record["record_hash"] else "updated"
    )
    cursor.execute(
        """
        INSERT INTO issues (
            project_id, task_id, custom_id, title, clickup_url,
            description, markdown_description, priority, assignees, tags, raw_task_json,
            source_space_id, issue_type_field_id, issue_type_option_id,
            issue_type_name, environment, raw_status, status_category,
            status_color, created_at, updated_at, closed_at,
            parent_task_id, is_subtask, is_reportable,
            home_list_id, home_list_name, rca_text, ca_text, pa_text,
            rca_present, ca_present, pa_present,
            first_seen_at, last_seen_at, source_updated_at, record_hash, ai_source_hash
        ) VALUES (
            %(project_id)s, %(task_id)s, %(custom_id)s, %(title)s, %(clickup_url)s,
            %(description)s, %(markdown_description)s, %(priority)s,
            %(assignees_json)s::jsonb, %(tags_json)s::jsonb, %(raw_task_json_text)s::jsonb,
            %(space_id)s, %(issue_type_field_id)s, %(issue_type_option_id)s,
            %(issue_type_name)s, %(environment)s, %(raw_status)s,
            %(status_category)s, %(status_color)s, %(created_at)s,
            %(updated_at)s, %(closed_at)s, %(parent_task_id)s,
            %(is_subtask)s, TRUE, %(home_list_id)s, %(home_list_name)s,
            %(rca_text)s, %(ca_text)s, %(pa_text)s,
            %(rca_present)s, %(ca_present)s, %(pa_present)s,
            %(now)s, %(now)s, %(updated_at)s, %(record_hash)s, %(ai_source_hash)s
        )
        ON CONFLICT (project_id, task_id) DO UPDATE SET
            custom_id = EXCLUDED.custom_id,
            title = EXCLUDED.title,
            clickup_url = EXCLUDED.clickup_url,
            description = EXCLUDED.description,
            markdown_description = EXCLUDED.markdown_description,
            priority = EXCLUDED.priority,
            assignees = EXCLUDED.assignees,
            tags = EXCLUDED.tags,
            raw_task_json = EXCLUDED.raw_task_json,
            source_space_id = EXCLUDED.source_space_id,
            issue_type_field_id = EXCLUDED.issue_type_field_id,
            issue_type_option_id = EXCLUDED.issue_type_option_id,
            issue_type_name = EXCLUDED.issue_type_name,
            environment = EXCLUDED.environment,
            raw_status = EXCLUDED.raw_status,
            status_category = EXCLUDED.status_category,
            status_color = EXCLUDED.status_color,
            created_at = EXCLUDED.created_at,
            updated_at = EXCLUDED.updated_at,
            closed_at = EXCLUDED.closed_at,
            parent_task_id = EXCLUDED.parent_task_id,
            is_subtask = EXCLUDED.is_subtask,
            is_reportable = TRUE,
            home_list_id = EXCLUDED.home_list_id,
            home_list_name = EXCLUDED.home_list_name,
            rca_text = EXCLUDED.rca_text,
            ca_text = EXCLUDED.ca_text,
            pa_text = EXCLUDED.pa_text,
            rca_present = EXCLUDED.rca_present,
            ca_present = EXCLUDED.ca_present,
            pa_present = EXCLUDED.pa_present,
            last_seen_at = EXCLUDED.last_seen_at,
            source_updated_at = EXCLUDED.source_updated_at,
            record_hash = EXCLUDED.record_hash,
            ai_source_hash = EXCLUDED.ai_source_hash
        """,
        {
            **record,
            "project_id": project["project_id"],
            "space_id": project.get("space_id"),
            "now": now,
            "assignees_json": json.dumps(record.get("assignees", [])),
            "tags_json": json.dumps(record.get("tags", [])),
            "raw_task_json_text": json.dumps(record.get("raw_task_json"), default=str),
        },
    )
    return change


def replace_locations(cursor: Any, project_id: UUID, record: dict[str, Any]) -> None:
    cursor.execute(
        "DELETE FROM issue_locations WHERE project_id = %s AND task_id = %s",
        (project_id, record["task_id"]),
    )
    for location in record["locations"]:
        cursor.execute(
            """
            INSERT INTO issue_locations (
                project_id, task_id, list_id, list_name,
                folder_id, folder_name, is_home_location
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                project_id,
                record["task_id"],
                location["list_id"],
                location["list_name"],
                location["folder_id"],
                location["folder_name"],
                location["is_home_location"],
            ),
        )


def snapshot_if_changed(
    cursor: Any,
    project_id: UUID,
    sync_run_id: int,
    record: dict[str, Any],
    now: datetime,
) -> None:
    cursor.execute(
        """
        SELECT record_hash
        FROM issue_snapshots
        WHERE project_id = %s AND task_id = %s
        ORDER BY captured_at DESC
        LIMIT 1
        """,
        (project_id, record["task_id"]),
    )
    latest = cursor.fetchone()
    if latest and latest["record_hash"] == record["record_hash"]:
        return
    cursor.execute(
        """
        INSERT INTO issue_snapshots (
            project_id, task_id, sync_run_id, captured_at,
            raw_status, environment, rca_present, ca_present, pa_present,
            rca_text, ca_text, pa_text, record_hash
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            project_id,
            record["task_id"],
            sync_run_id,
            now,
            record["raw_status"],
            record["environment"],
            record["rca_present"],
            record["ca_present"],
            record["pa_present"],
            record["rca_text"],
            record["ca_text"],
            record["pa_text"],
            record["record_hash"],
        ),
    )
