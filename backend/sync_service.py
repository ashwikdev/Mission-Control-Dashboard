from __future__ import annotations

import logging
import subprocess
import sys
import threading
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from .config import REFRESH_ENABLED, REFRESH_TIMEOUT_SECONDS, SYNC_SCRIPT
from .database import get_connection
from .errors import ApiError

logger = logging.getLogger("crd_api.sync")

_state_lock = threading.Lock()
_project_states: dict[str, dict[str, Any]] = {}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def refresh_enabled() -> bool:
    return REFRESH_ENABLED and SYNC_SCRIPT.is_file()


def _db_running(project_id: str) -> bool:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM sync_runs
                    WHERE project_id = %s
                      AND status = 'running'
                      AND started_at > NOW() - INTERVAL '2 hours'
                ) AS running
                """,
                (project_id,),
            )
            row = cursor.fetchone() or {}
    return bool(row.get("running"))


def is_running(project_id: str) -> bool:
    with _state_lock:
        if _project_states.get(project_id, {}).get("state") == "running":
            return True
    return _db_running(project_id)


def get_state(project_id: str) -> dict[str, Any]:
    with _state_lock:
        memory = dict(
            _project_states.get(
                project_id,
                {
                    "project_id": project_id,
                    "state": "idle",
                    "started_at": None,
                    "completed_at": None,
                    "error": None,
                },
            )
        )

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT status, started_at, completed_at, error_message
                FROM sync_runs
                WHERE project_id = %s
                ORDER BY id DESC
                LIMIT 1
                """,
                (project_id,),
            )
            row = cursor.fetchone()

    if memory["state"] == "running" or row is None:
        return memory
    return {
        "project_id": project_id,
        "state": row["status"],
        "started_at": row["started_at"].isoformat() if row["started_at"] else None,
        "completed_at": row["completed_at"].isoformat() if row["completed_at"] else None,
        "error": row["error_message"],
    }


def _set_state(project_id: str, **changes: Any) -> None:
    with _state_lock:
        current = _project_states.setdefault(
            project_id,
            {
                "project_id": project_id,
                "state": "idle",
                "started_at": None,
                "completed_at": None,
                "error": None,
            },
        )
        current.update(changes)


def _run(project_id: str) -> None:
    try:
        completed = subprocess.run(
            [sys.executable, str(SYNC_SCRIPT), "--project-id", project_id],
            cwd=str(SYNC_SCRIPT.parent.parent),
            capture_output=True,
            text=True,
            timeout=REFRESH_TIMEOUT_SECONDS,
            check=False,
        )
        if completed.stdout:
            logger.info("Project %s sync output:\n%s", project_id, completed.stdout[-6000:])
        if completed.returncode != 0:
            logger.error(
                "Project %s sync failed with exit code %s. stderr=%s",
                project_id,
                completed.returncode,
                completed.stderr[-6000:],
            )
            _set_state(
                project_id,
                state="failed",
                completed_at=utc_now_iso(),
                error="Synchronization failed. Check backend logs.",
            )
            return
        _set_state(
            project_id,
            state="success",
            completed_at=utc_now_iso(),
            error=None,
        )
    except subprocess.TimeoutExpired:
        logger.exception("Project %s sync timed out", project_id)
        _set_state(
            project_id,
            state="failed",
            completed_at=utc_now_iso(),
            error="Synchronization timed out.",
        )
    except Exception:
        logger.exception("Unexpected project %s sync failure", project_id)
        _set_state(
            project_id,
            state="failed",
            completed_at=utc_now_iso(),
            error="Synchronization failed. Check backend logs.",
        )


def start_refresh(project_id: UUID | str) -> dict[str, Any]:
    project_id_text = str(project_id)
    if not refresh_enabled():
        raise ApiError(
            "INTERNAL_ERROR",
            "Project refresh is disabled or the Version 4 ETL file was not found.",
            503,
        )
    if is_running(project_id_text):
        raise ApiError(
            "PROJECT_SYNC_RUNNING",
            "This project already has a synchronization in progress.",
            409,
        )

    started_at = utc_now_iso()
    _set_state(
        project_id_text,
        state="running",
        started_at=started_at,
        completed_at=None,
        error=None,
    )
    worker = threading.Thread(
        target=_run,
        args=(project_id_text,),
        name=f"crd-sync-{project_id_text}",
        daemon=True,
    )
    worker.start()
    return {
        "project_id": project_id_text,
        "state": "running",
        "started_at": started_at,
    }
