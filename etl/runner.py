"""One-project synchronization orchestration."""

from __future__ import annotations

import json
import os
from collections import Counter
from typing import Any
from uuid import UUID

from backend.clickup_service import ClickUpClient, audit_fields, discover_lists
from backend.database import get_connection

from .config import JSON_OUTPUT_DIR, LOGGER
from .discovery_store import save_discovery
from .extraction import collect_records
from .issue_store import existing_issue_count, replace_locations, snapshot_if_changed, upsert_issue
from .normalization import utc_now
from .sync_store import (
    acquire_project_lock,
    finish_failure,
    finish_success,
    load_project,
    project_scope,
    release_project_lock,
    start_sync_run,
)


def write_snapshot(project: dict[str, Any], records: list[dict[str, Any]], metadata: dict[str, Any]) -> None:
    JSON_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output = JSON_OUTPUT_DIR / f"{project['project_id']}.json"
    temporary = output.with_suffix(f".json.{os.getpid()}.tmp")
    payload = {
        "schema_version": "4.0",
        "project": {
            "project_id": str(project["project_id"]),
            "clickup_id": project["clickup_id"],
            "name": project["name"],
            "scope_type": project["scope_type"],
        },
        "generated_at": utc_now().isoformat(),
        "sync": metadata,
        "issues": records,
    }
    try:
        temporary.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


def run(project_id: UUID, *, allow_empty: bool, write_json: bool) -> int:
    started_at = utc_now()
    sync_run_id: int | None = None
    with get_connection() as connection:
        if not acquire_project_lock(connection, project_id):
            LOGGER.error("Project %s is already synchronizing", project_id)
            return 2
        try:
            project = load_project(connection, project_id)
            sync_run_id = start_sync_run(connection, project, started_at)
            client = ClickUpClient()
            scope = project_scope(project)
            lists = discover_lists(client, scope)
            if not lists:
                raise RuntimeError("No active Lists were found in the project scope.")

            mappings, list_results, warnings = audit_fields(client, lists)
            save_discovery(connection, project_id, lists, mappings, list_results, warnings)
            supported = {
                item["list"].list_id for item in list_results if item["is_supported"]
            }
            supported_lists = [item for item in lists if item.list_id in supported]
            if not supported_lists:
                raise RuntimeError("No Lists have a usable Issue Type - Web mapping.")

            records, occurrences, failed_lists = collect_records(
                client,
                supported_lists,
                mappings,
            )
            previous_count = existing_issue_count(connection, project_id)
            if not records and previous_count > 0 and not allow_empty:
                raise RuntimeError(
                    "The sync returned zero issues while previous data exists; existing data was preserved."
                )

            now = utc_now()
            counts: Counter[str] = Counter()
            try:
                with connection.cursor() as cursor:
                    for record in records:
                        change = upsert_issue(cursor, project, record, now)
                        counts[change] += 1
                        replace_locations(cursor, project_id, record)
                        snapshot_if_changed(cursor, project_id, sync_run_id, record, now)

                    if not failed_lists:
                        cursor.execute(
                            """
                            UPDATE issues
                            SET is_reportable = FALSE
                            WHERE project_id = %s
                              AND is_reportable = TRUE
                              AND last_seen_at < %s
                            """,
                            (project_id, now),
                        )
                        counts["deactivated"] = int(cursor.rowcount or 0)
                connection.commit()
            except Exception:
                connection.rollback()
                raise

            sync_status = finish_success(
                connection,
                project,
                sync_run_id,
                records,
                occurrences,
                len(supported_lists),
                failed_lists,
                counts,
                now,
                warnings,
            )
            if write_json:
                write_snapshot(
                    project,
                    records,
                    {
                        "status": sync_status,
                        "started_at": started_at.isoformat(),
                        "completed_at": now.isoformat(),
                        "lists_expected": len(supported_lists),
                        "lists_failed": len(failed_lists),
                        "task_occurrences": occurrences,
                        "unique_issues": len(records),
                    },
                )
            LOGGER.info(
                "Project %s sync %s: issues=%s inserted=%s updated=%s unchanged=%s deactivated=%s",
                project_id,
                sync_status,
                len(records),
                counts["inserted"],
                counts["updated"],
                counts["unchanged"],
                counts["deactivated"],
            )
            return 0
        except Exception as error:
            finish_failure(connection, project_id, sync_run_id, error)
            return 1
        finally:
            try:
                release_project_lock(connection, project_id)
            except Exception:
                LOGGER.exception("Could not release project advisory lock")

