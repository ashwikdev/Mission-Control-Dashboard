from __future__ import annotations

import logging
import math
import subprocess
import sys
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

import psycopg
from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row

import secrets_local


# -----------------------------------------------------------------------------
# Application configuration
# -----------------------------------------------------------------------------

APP_TITLE = "CRD Dashboard API"
APP_VERSION = "1.0.0"
REPORTING_TIMEZONE = "Asia/Kolkata"
DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SYNC_SCRIPT = PROJECT_ROOT / "CRD_3.2.py"
SYNC_SCRIPT = Path(
    getattr(secrets_local, "CRD_SYNC_SCRIPT", DEFAULT_SYNC_SCRIPT)
).expanduser()
REFRESH_CONFIG_ENABLED = bool(
    getattr(secrets_local, "CRD_REFRESH_ENABLED", True)
)
REFRESH_TIMEOUT_SECONDS = int(
    getattr(secrets_local, "CRD_REFRESH_TIMEOUT_SECONDS", 1800)
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("crd_api")

app = FastAPI(
    title=APP_TITLE,
    version=APP_VERSION,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -----------------------------------------------------------------------------
# Database helpers
# -----------------------------------------------------------------------------


def get_connection() -> psycopg.Connection[Any]:
    """Create a PostgreSQL connection using local-only configuration."""
    return psycopg.connect(
        host=secrets_local.POSTGRES_HOST,
        port=secrets_local.POSTGRES_PORT,
        dbname=secrets_local.POSTGRES_DB,
        user=secrets_local.POSTGRES_USER,
        password=secrets_local.POSTGRES_PASSWORD,
        row_factory=dict_row,
    )


def iso_or_none(value: Any) -> str | None:
    """Convert dates and datetimes to stable ISO 8601 strings."""
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def require_valid_date_range(
    from_date: date | None,
    to_date: date | None,
) -> None:
    if from_date and to_date and to_date <= from_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The 'to' date must be later than the 'from' date.",
        )


def append_date_conditions(
    conditions: list[str],
    params: list[Any],
    from_date: date | None,
    to_date: date | None,
    column: str = "i.created_at",
) -> None:
    """Append inclusive-from/exclusive-to IST date conditions."""
    if from_date:
        conditions.append(
            f"{column} >= (%s::date AT TIME ZONE '{REPORTING_TIMEZONE}')"
        )
        params.append(from_date)

    if to_date:
        conditions.append(
            f"{column} < (%s::date AT TIME ZONE '{REPORTING_TIMEZONE}')"
        )
        params.append(to_date)


def get_last_successful_sync(connection: psycopg.Connection[Any]) -> str | None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT completed_at
            FROM sync_runs
            WHERE status = 'success'
              AND completed_at IS NOT NULL
            ORDER BY completed_at DESC
            LIMIT 1;
            """
        )
        row = cursor.fetchone()
    return iso_or_none(row["completed_at"]) if row else None


def format_period_label(
    from_date: date | None,
    to_date: date | None,
) -> str:
    def display_day(value: date) -> str:
        return f"{value.strftime('%b')} {value.day}, {value.year}"

    if from_date and to_date:
        inclusive_end = to_date - timedelta(days=1)
        if from_date.year == inclusive_end.year:
            if from_date.month == inclusive_end.month:
                return (
                    f"{from_date.strftime('%b')} {from_date.day} – "
                    f"{inclusive_end.day}, {inclusive_end.year}"
                )
            return (
                f"{from_date.strftime('%b')} {from_date.day} – "
                f"{inclusive_end.strftime('%b')} {inclusive_end.day}, "
                f"{inclusive_end.year}"
            )
        return f"{display_day(from_date)} – {display_day(inclusive_end)}"

    if from_date:
        return f"From {display_day(from_date)}"
    if to_date:
        return f"Before {display_day(to_date)}"
    return "All time"


def database_unavailable(error: Exception) -> HTTPException:
    logger.exception("PostgreSQL operation failed", exc_info=error)
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Database query failed.",
    )


# -----------------------------------------------------------------------------
# Health and metadata
# -----------------------------------------------------------------------------


@app.get("/api/health")
def health() -> Any:
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 AS database_check;")
                cursor.fetchone()

        return {
            "status": "healthy",
            "database": "connected",
        }
    except Exception:
        logger.exception("Health check failed")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "database": "disconnected",
                "error": "Database connection failed",
            },
        )


@app.get("/api/meta")
def get_meta() -> dict[str, Any]:
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT
                        COUNT(*) FILTER (WHERE is_reportable = TRUE)
                            AS loaded_issue_count,
                        MIN(
                            (created_at AT TIME ZONE '{REPORTING_TIMEZONE}')::date
                        ) FILTER (
                            WHERE is_reportable = TRUE
                              AND created_at IS NOT NULL
                        ) AS available_from,
                        MAX(
                            (created_at AT TIME ZONE '{REPORTING_TIMEZONE}')::date
                        ) FILTER (
                            WHERE is_reportable = TRUE
                              AND created_at IS NOT NULL
                        ) AS available_to
                    FROM issues;
                    """
                )
                summary = cursor.fetchone() or {}

                cursor.execute(
                    """
                    SELECT DISTINCT raw_status
                    FROM issues
                    WHERE is_reportable = TRUE
                      AND raw_status IS NOT NULL
                      AND BTRIM(raw_status) <> ''
                    ORDER BY raw_status;
                    """
                )
                statuses = [row["raw_status"] for row in cursor.fetchall()]

                cursor.execute(
                    """
                    SELECT DISTINCT
                        il.folder_id,
                        il.folder_name,
                        il.list_id,
                        il.list_name
                    FROM issue_locations AS il
                    JOIN issues AS i ON i.task_id = il.task_id
                    WHERE i.is_reportable = TRUE
                    ORDER BY
                        il.folder_name NULLS LAST,
                        il.list_name,
                        il.list_id;
                    """
                )
                locations = [dict(row) for row in cursor.fetchall()]

            last_sync = get_last_successful_sync(connection)

        loaded_count = int(summary.get("loaded_issue_count") or 0)
        warnings: list[str] = []
        if loaded_count == 0:
            warnings.append("No reportable issues are currently loaded.")
        if last_sync is None:
            warnings.append("No successful synchronization has been recorded.")

        return {
            "source": {
                "source": "postgresql",
                "loaded_issue_count": loaded_count,
            },
            "refresh": {
                "enabled": refresh_is_enabled(),
                "running": refresh_is_running(),
            },
            "warnings": warnings,
            "data_capabilities": {
                "environment": True,
                "updated_at": True,
                "closed_at": True,
                "subtasks": True,
                "locations": True,
            },
            "available_date_range": {
                "from": iso_or_none(summary.get("available_from")),
                "to": iso_or_none(summary.get("available_to")),
            },
            "last_successful_sync": last_sync,
            "timezone": REPORTING_TIMEZONE,
            "week_starts_on": "monday",
            "statuses": statuses,
            "environments": ["production", "uat", "unknown"],
            "locations": locations,
        }
    except psycopg.Error as error:
        raise database_unavailable(error) from error


# -----------------------------------------------------------------------------
# Metrics
# -----------------------------------------------------------------------------


def empty_environment_metrics() -> dict[str, Any]:
    return {
        "count": 0,
        "rca": {"present": 0, "missing": 0, "total": 0},
        "ca": {"present": 0, "missing": 0, "total": 0},
        "pa": {"present": 0, "missing": 0, "total": 0},
        "all_three_present": 0,
    }


@app.get("/api/metrics")
def get_metrics(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
) -> dict[str, Any]:
    require_valid_date_range(from_date, to_date)

    conditions = [
        "i.is_reportable = TRUE",
        "i.is_subtask = FALSE",
    ]
    params: list[Any] = []
    append_date_conditions(conditions, params, from_date, to_date)
    where_clause = " AND ".join(conditions)

    metrics = {
        "production": empty_environment_metrics(),
        "uat": empty_environment_metrics(),
        "unknown": empty_environment_metrics(),
    }

    query = f"""
        SELECT
            COALESCE(i.environment, 'unknown') AS environment,
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE i.rca_present) AS rca_present,
            COUNT(*) FILTER (WHERE i.ca_present) AS ca_present,
            COUNT(*) FILTER (WHERE i.pa_present) AS pa_present,
            COUNT(*) FILTER (
                WHERE i.rca_present
                  AND i.ca_present
                  AND i.pa_present
            ) AS all_three_present
        FROM issues AS i
        WHERE {where_clause}
        GROUP BY COALESCE(i.environment, 'unknown')
        ORDER BY environment;
    """

    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, params)
                rows = cursor.fetchall()

            last_refreshed_at = get_last_successful_sync(connection)

        for row in rows:
            environment = row["environment"]
            if environment not in metrics:
                environment = "unknown"

            total = int(row["total"] or 0)
            rca_present = int(row["rca_present"] or 0)
            ca_present = int(row["ca_present"] or 0)
            pa_present = int(row["pa_present"] or 0)

            metrics[environment] = {
                "count": total,
                "rca": {
                    "present": rca_present,
                    "missing": total - rca_present,
                    "total": total,
                },
                "ca": {
                    "present": ca_present,
                    "missing": total - ca_present,
                    "total": total,
                },
                "pa": {
                    "present": pa_present,
                    "missing": total - pa_present,
                    "total": total,
                },
                "all_three_present": int(row["all_three_present"] or 0),
            }

        return {
            "period": {
                "from": iso_or_none(from_date),
                "to": iso_or_none(to_date),
                "timezone": REPORTING_TIMEZONE,
                "basis": "created_at",
                "label": format_period_label(from_date, to_date),
            },
            "metrics": metrics,
            "last_refreshed_at": last_refreshed_at,
        }
    except psycopg.Error as error:
        raise database_unavailable(error) from error


# -----------------------------------------------------------------------------
# Issue list and details
# -----------------------------------------------------------------------------


EnvironmentFilter = Literal["production", "uat", "unknown"]
PresenceFilter = Literal["present", "missing"]
SortFilter = Literal[
    "-created_at",
    "created_at",
    "status",
    "completeness",
    "title",
]

SORT_SQL = {
    "-created_at": "i.created_at DESC NULLS LAST, i.task_id ASC",
    "created_at": "i.created_at ASC NULLS LAST, i.task_id ASC",
    "status": (
        "i.raw_status ASC NULLS LAST, "
        "i.created_at DESC NULLS LAST, i.task_id ASC"
    ),
    "completeness": (
        "(i.rca_present::int + i.ca_present::int + i.pa_present::int) "
        "DESC, i.created_at DESC NULLS LAST, i.task_id ASC"
    ),
    "title": "i.title ASC, i.task_id ASC",
}


def build_issue_conditions(
    *,
    from_date: date | None,
    to_date: date | None,
    environment: EnvironmentFilter | None,
    raw_status: str | None,
    rca: PresenceFilter | None,
    ca: PresenceFilter | None,
    pa: PresenceFilter | None,
    search: str | None,
    include_subtasks: bool,
) -> tuple[list[str], list[Any]]:
    require_valid_date_range(from_date, to_date)

    conditions = ["i.is_reportable = TRUE"]
    params: list[Any] = []

    if not include_subtasks:
        conditions.append("i.is_subtask = FALSE")

    append_date_conditions(conditions, params, from_date, to_date)

    if environment:
        conditions.append("COALESCE(i.environment, 'unknown') = %s")
        params.append(environment)

    if raw_status:
        conditions.append("LOWER(i.raw_status) = LOWER(%s)")
        params.append(raw_status.strip())

    for api_value, column_name in (
        (rca, "i.rca_present"),
        (ca, "i.ca_present"),
        (pa, "i.pa_present"),
    ):
        if api_value == "present":
            conditions.append(f"{column_name} = TRUE")
        elif api_value == "missing":
            conditions.append(f"{column_name} = FALSE")

    normalized_search = search.strip() if search else None
    if normalized_search:
        pattern = f"%{normalized_search}%"
        conditions.append(
            "(i.title ILIKE %s OR COALESCE(i.custom_id, '') ILIKE %s)"
        )
        params.extend([pattern, pattern])

    return conditions, params


def default_location(
    *,
    folder_id: str | None = None,
    folder_name: str | None = None,
    list_id: str | None = None,
    list_name: str | None = None,
) -> dict[str, str | None]:
    return {
        "folder_id": folder_id,
        "folder_name": folder_name,
        "list_id": list_id,
        "list_name": list_name or "Unknown List",
    }


@app.get("/api/issues")
def get_issues(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    environment: EnvironmentFilter | None = None,
    raw_status: str | None = Query(default=None, alias="status"),
    rca: PresenceFilter | None = None,
    ca: PresenceFilter | None = None,
    pa: PresenceFilter | None = None,
    search: str | None = None,
    include_subtasks: bool = False,
    sort: SortFilter = "-created_at",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(
        default=DEFAULT_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE,
    ),
) -> dict[str, Any]:
    conditions, params = build_issue_conditions(
        from_date=from_date,
        to_date=to_date,
        environment=environment,
        raw_status=raw_status,
        rca=rca,
        ca=ca,
        pa=pa,
        search=search,
        include_subtasks=include_subtasks,
    )

    where_clause = " AND ".join(conditions)
    order_clause = SORT_SQL[sort]
    offset = (page - 1) * page_size

    count_query = f"""
        SELECT COUNT(*) AS total_items
        FROM issues AS i
        WHERE {where_clause};
    """

    list_query = f"""
        SELECT
            i.task_id,
            i.custom_id,
            i.title,
            COALESCE(i.environment, 'unknown') AS environment,
            i.raw_status AS status,
            COALESCE(primary_location.folder_id, NULL) AS folder_id,
            COALESCE(primary_location.folder_name, NULL) AS folder_name,
            COALESCE(primary_location.list_id, i.home_list_id) AS list_id,
            COALESCE(
                primary_location.list_name,
                i.home_list_name,
                'Unknown List'
            ) AS list_name,
            i.created_at AS date_created_utc,
            i.is_subtask,
            i.parent_task_id,
            i.rca_present,
            i.ca_present,
            i.pa_present
        FROM issues AS i
        LEFT JOIN LATERAL (
            SELECT
                il.folder_id,
                il.folder_name,
                il.list_id,
                il.list_name
            FROM issue_locations AS il
            WHERE il.task_id = i.task_id
            ORDER BY
                il.is_home_location DESC,
                il.folder_name NULLS LAST,
                il.list_name,
                il.list_id
            LIMIT 1
        ) AS primary_location ON TRUE
        WHERE {where_clause}
        ORDER BY {order_clause}
        LIMIT %s OFFSET %s;
    """

    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(count_query, params)
                count_row = cursor.fetchone() or {"total_items": 0}
                total_items = int(count_row["total_items"] or 0)

                cursor.execute(list_query, [*params, page_size, offset])
                rows = cursor.fetchall()

        items = []
        for row in rows:
            items.append(
                {
                    "task_id": row["task_id"],
                    "custom_id": row["custom_id"],
                    "title": row["title"],
                    "environment": row["environment"],
                    "status": row["status"],
                    "location": default_location(
                        folder_id=row["folder_id"],
                        folder_name=row["folder_name"],
                        list_id=row["list_id"],
                        list_name=row["list_name"],
                    ),
                    "date_created_utc": iso_or_none(
                        row["date_created_utc"]
                    ),
                    "is_subtask": bool(row["is_subtask"]),
                    "parent_task_id": row["parent_task_id"],
                    "rca": {"present": bool(row["rca_present"])},
                    "ca": {"present": bool(row["ca_present"])},
                    "pa": {"present": bool(row["pa_present"])},
                }
            )

        total_pages = (
            math.ceil(total_items / page_size) if total_items else 0
        )

        return {
            "items": items,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total_items": total_items,
                "total_pages": total_pages,
            },
            "applied_filters": {
                "from": iso_or_none(from_date),
                "to": iso_or_none(to_date),
                "environment": environment,
                "status": raw_status.strip() if raw_status else None,
                "rca": rca,
                "ca": ca,
                "pa": pa,
                "search": search.strip() if search else None,
                "include_subtasks": include_subtasks,
                "sort": sort,
            },
        }
    except psycopg.Error as error:
        raise database_unavailable(error) from error


@app.get("/api/issues/{task_id}")
def get_issue_detail(task_id: str) -> dict[str, Any]:
    issue_query = """
        SELECT
            i.task_id,
            i.custom_id,
            i.title,
            i.clickup_url AS url,
            COALESCE(i.environment, 'unknown') AS environment,
            i.raw_status AS status,
            i.created_at AS date_created_utc,
            i.updated_at AS date_updated_utc,
            i.closed_at AS date_closed_utc,
            i.is_subtask,
            i.parent_task_id,
            i.home_list_id,
            i.home_list_name,
            i.rca_present,
            i.rca_text,
            i.ca_present,
            i.ca_text,
            i.pa_present,
            i.pa_text,
            primary_location.folder_id,
            primary_location.folder_name,
            primary_location.list_id,
            primary_location.list_name
        FROM issues AS i
        LEFT JOIN LATERAL (
            SELECT
                il.folder_id,
                il.folder_name,
                il.list_id,
                il.list_name
            FROM issue_locations AS il
            WHERE il.task_id = i.task_id
            ORDER BY
                il.is_home_location DESC,
                il.folder_name NULLS LAST,
                il.list_name,
                il.list_id
            LIMIT 1
        ) AS primary_location ON TRUE
        WHERE i.task_id = %s
          AND i.is_reportable = TRUE
        LIMIT 1;
    """

    locations_query = """
        SELECT
            folder_id,
            folder_name,
            list_id,
            list_name,
            is_home_location AS is_primary
        FROM issue_locations
        WHERE task_id = %s
        ORDER BY
            is_home_location DESC,
            folder_name NULLS LAST,
            list_name,
            list_id;
    """

    parent_query = """
        SELECT task_id, custom_id, title
        FROM issues
        WHERE task_id = %s
        LIMIT 1;
    """

    subtasks_query = """
        SELECT task_id, custom_id, title, raw_status AS status
        FROM issues
        WHERE parent_task_id = %s
          AND is_reportable = TRUE
        ORDER BY created_at ASC NULLS LAST, task_id ASC;
    """

    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(issue_query, [task_id])
                issue = cursor.fetchone()

                if issue is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Issue not found",
                    )

                cursor.execute(locations_query, [task_id])
                location_rows = cursor.fetchall()

                parent = None
                if issue["parent_task_id"]:
                    cursor.execute(parent_query, [issue["parent_task_id"]])
                    parent_row = cursor.fetchone()
                    if parent_row:
                        parent = dict(parent_row)

                cursor.execute(subtasks_query, [task_id])
                subtasks = [dict(row) for row in cursor.fetchall()]

        locations = [
            {
                "folder_id": row["folder_id"],
                "folder_name": row["folder_name"],
                "list_id": row["list_id"],
                "list_name": row["list_name"],
                "is_primary": bool(row["is_primary"]),
            }
            for row in location_rows
        ]

        primary_location = default_location(
            folder_id=issue["folder_id"],
            folder_name=issue["folder_name"],
            list_id=issue["list_id"] or issue["home_list_id"],
            list_name=issue["list_name"] or issue["home_list_name"],
        )

        return {
            "task_id": issue["task_id"],
            "custom_id": issue["custom_id"],
            "title": issue["title"],
            "url": issue["url"],
            "environment": issue["environment"],
            "status": issue["status"],
            "location": primary_location,
            "locations": locations,
            "date_created_utc": iso_or_none(issue["date_created_utc"]),
            "date_updated_utc": iso_or_none(issue["date_updated_utc"]),
            "date_closed_utc": iso_or_none(issue["date_closed_utc"]),
            "is_subtask": bool(issue["is_subtask"]),
            "parent_task_id": issue["parent_task_id"],
            "parent": parent,
            "subtasks": subtasks,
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
        }
    except HTTPException:
        raise
    except psycopg.Error as error:
        raise database_unavailable(error) from error


# -----------------------------------------------------------------------------
# Refresh process
# -----------------------------------------------------------------------------


_refresh_lock = threading.Lock()
_refresh_state_lock = threading.Lock()
_refresh_state: dict[str, Any] = {
    "state": "idle",
    "started_at": None,
    "completed_at": None,
    "error": None,
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def refresh_is_enabled() -> bool:
    return REFRESH_CONFIG_ENABLED and SYNC_SCRIPT.is_file()


def refresh_is_running() -> bool:
    with _refresh_state_lock:
        return _refresh_state["state"] == "running"


def set_refresh_state(**changes: Any) -> None:
    with _refresh_state_lock:
        _refresh_state.update(changes)


def run_refresh_process() -> None:
    if not _refresh_lock.acquire(blocking=False):
        return

    try:
        set_refresh_state(
            state="running",
            started_at=utc_now_iso(),
            completed_at=None,
            error=None,
        )

        logger.info("Starting CRD synchronization: %s", SYNC_SCRIPT)
        completed = subprocess.run(
            [sys.executable, str(SYNC_SCRIPT)],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=REFRESH_TIMEOUT_SECONDS,
            check=False,
        )

        if completed.returncode != 0:
            safe_error = "CRD synchronization failed. Check the backend logs."
            logger.error(
                "CRD synchronization failed with exit code %s. stderr=%s",
                completed.returncode,
                completed.stderr[-4000:],
            )
            set_refresh_state(
                state="failed",
                completed_at=utc_now_iso(),
                error=safe_error,
            )
            return

        if completed.stdout:
            logger.info("CRD synchronization output:\n%s", completed.stdout[-4000:])

        set_refresh_state(
            state="success",
            completed_at=utc_now_iso(),
            error=None,
        )
        logger.info("CRD synchronization completed successfully")

    except subprocess.TimeoutExpired:
        logger.exception("CRD synchronization timed out")
        set_refresh_state(
            state="failed",
            completed_at=utc_now_iso(),
            error="CRD synchronization timed out. Check the backend logs.",
        )
    except Exception:
        logger.exception("Unexpected CRD synchronization failure")
        set_refresh_state(
            state="failed",
            completed_at=utc_now_iso(),
            error="CRD synchronization failed. Check the backend logs.",
        )
    finally:
        _refresh_lock.release()


@app.post("/api/refresh", status_code=status.HTTP_202_ACCEPTED)
def start_refresh() -> dict[str, Any]:
    if not refresh_is_enabled():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Refresh is disabled or CRD_3.2.py was not found at the "
                "configured path."
            ),
        )

    # Reserve the running state before starting the worker. This closes the
    # small race where two nearly simultaneous requests could both start.
    with _refresh_state_lock:
        if _refresh_state["state"] == "running":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A refresh is already running.",
            )
        _refresh_state.update(
            {
                "state": "running",
                "started_at": utc_now_iso(),
                "completed_at": None,
                "error": None,
            }
        )

    worker = threading.Thread(
        target=run_refresh_process,
        name="crd-refresh",
        daemon=True,
    )
    worker.start()

    return {
        "state": "running",
        "message": "CRD synchronization started.",
    }


@app.get("/api/refresh/status")
def get_refresh_status() -> dict[str, Any]:
    with _refresh_state_lock:
        return dict(_refresh_state)
