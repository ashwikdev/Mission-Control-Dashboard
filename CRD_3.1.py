from __future__ import annotations

import json
import logging
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any, Iterator

import requests
import secrets_local as secrets

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # Database mode is optional during local transition.
    psycopg = None
    dict_row = None


BASE_URL = "https://api.clickup.com/api/v2"
REQUEST_TIMEOUT_SECONDS = 30
SCHEMA_VERSION = "2.0"

CLICKUP_TOKEN = secrets.CLICKUP_TOKEN
CLICKUP_SPACE_ID = str(secrets.CLICKUP_SPACE_ID)
CLICKUP_SPACE_NAME = secrets.CLICKUP_SPACE_NAME

HEADERS = {
    "Authorization": CLICKUP_TOKEN,
    "Accept": "application/json",
}

COMPONENT_FIELD_NAME = getattr(secrets, "CLICKUP_COMPONENT_FIELD_NAME", "Component")
CRD_COMPONENT_VALUE = getattr(
    secrets,
    "CLICKUP_CRD_COMPONENT_VALUE",
    "Customer - Reported Defects",
)

ENVIRONMENT_FIELD_NAME = getattr(
    secrets,
    "CLICKUP_ENVIRONMENT_FIELD_NAME",
    "Environment",
)
PRODUCTION_VALUES = {
    str(value).strip().lower()
    for value in getattr(
        secrets,
        "CLICKUP_PRODUCTION_VALUES",
        ["production", "prod", "external bug - prod"],
    )
}
UAT_VALUES = {
    str(value).strip().lower()
    for value in getattr(
        secrets,
        "CLICKUP_UAT_VALUES",
        ["uat", "external bug - uat"],
    )
}

RCA_FIELD_NAMES = {"rca", "root cause analysis"}
CA_FIELD_NAMES = {"ca", "corrective action"}
PA_FIELD_NAMES = {"pa", "preventive action"}

OUTPUT_FILE = Path(
    getattr(secrets, "CRD_JSON_OUTPUT_FILE", "nvt_groups_crd_report.json")
)
WRITE_JSON_SNAPSHOT = bool(getattr(secrets, "CRD_WRITE_JSON_SNAPSHOT", True))
WRITE_TO_POSTGRES = bool(getattr(secrets, "CRD_WRITE_TO_POSTGRES", False))

LOG_LEVEL = str(getattr(secrets, "CRD_LOG_LEVEL", "INFO")).upper()
LOG_FILE = Path(getattr(secrets, "CRD_LOG_FILE", "crd_sync.log"))


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sync_runs (
    id BIGSERIAL PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('running', 'success', 'failed')),
    lists_scanned INTEGER NOT NULL DEFAULT 0,
    task_occurrences_scanned INTEGER NOT NULL DEFAULT 0,
    unique_tasks_scanned INTEGER NOT NULL DEFAULT 0,
    issues_found INTEGER NOT NULL DEFAULT 0,
    inserted_count INTEGER NOT NULL DEFAULT 0,
    updated_count INTEGER NOT NULL DEFAULT 0,
    unchanged_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS issues (
    task_id TEXT PRIMARY KEY,
    custom_id TEXT,
    title TEXT NOT NULL,
    clickup_url TEXT,
    component TEXT,
    environment TEXT CHECK (environment IN ('production', 'uat', 'unknown')),
    raw_status TEXT,
    status_category TEXT,
    status_color TEXT,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ,
    closed_at TIMESTAMPTZ,
    parent_task_id TEXT,
    is_subtask BOOLEAN NOT NULL DEFAULT FALSE,
    is_reportable BOOLEAN NOT NULL DEFAULT TRUE,
    home_list_id TEXT,
    home_list_name TEXT,
    rca_text TEXT,
    ca_text TEXT,
    pa_text TEXT,
    rca_present BOOLEAN NOT NULL DEFAULT FALSE,
    ca_present BOOLEAN NOT NULL DEFAULT FALSE,
    pa_present BOOLEAN NOT NULL DEFAULT FALSE,
    first_seen_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL,
    source_updated_at TIMESTAMPTZ,
    record_hash TEXT
);

CREATE TABLE IF NOT EXISTS issue_locations (
    task_id TEXT NOT NULL REFERENCES issues(task_id) ON DELETE CASCADE,
    list_id TEXT NOT NULL,
    list_name TEXT NOT NULL,
    folder_id TEXT,
    folder_name TEXT,
    is_home_location BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (task_id, list_id)
);

CREATE TABLE IF NOT EXISTS issue_snapshots (
    id BIGSERIAL PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES issues(task_id) ON DELETE CASCADE,
    sync_run_id BIGINT NOT NULL REFERENCES sync_runs(id) ON DELETE CASCADE,
    captured_at TIMESTAMPTZ NOT NULL,
    raw_status TEXT,
    environment TEXT,
    rca_present BOOLEAN NOT NULL,
    ca_present BOOLEAN NOT NULL,
    pa_present BOOLEAN NOT NULL,
    rca_text TEXT,
    ca_text TEXT,
    pa_text TEXT,
    record_hash TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_issues_environment_created
    ON issues(environment, created_at);
CREATE INDEX IF NOT EXISTS idx_issues_status ON issues(raw_status);
CREATE INDEX IF NOT EXISTS idx_issues_parent_task ON issues(parent_task_id);
CREATE INDEX IF NOT EXISTS idx_issues_reportable_subtask
    ON issues(is_reportable, is_subtask);
CREATE INDEX IF NOT EXISTS idx_issue_locations_folder ON issue_locations(folder_id);
CREATE INDEX IF NOT EXISTS idx_issue_locations_list ON issue_locations(list_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_task_captured
    ON issue_snapshots(task_id, captured_at DESC);
"""


def configure_logging() -> logging.Logger:
    """Configure console and file logging for local development and production."""
    logger = logging.getLogger("crd_sync")
    logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
    logger.handlers.clear()

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


LOGGER = configure_logging()


def normalize(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().lower()


def clickup_timestamp(value: Any) -> str | None:
    """Convert ClickUp millisecond timestamps into UTC ISO timestamps."""
    if value in (None, ""):
        return None
    try:
        milliseconds = int(value)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(milliseconds / 1000, tz=timezone.utc).isoformat()


def get_json(endpoint: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    url = f"{BASE_URL}{endpoint}"
    response = requests.get(
        url,
        headers=HEADERS,
        params=params,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    if not response.ok:
        raise RuntimeError(
            "ClickUp request failed. "
            f"status={response.status_code} url={response.url} "
            f"response={response.text[:1000]}"
        )
    return response.json()


def get_folderless_lists() -> list[dict[str, Any]]:
    data = get_json(
        f"/space/{CLICKUP_SPACE_ID}/list",
        params={"archived": "false"},
    )
    return [
        {
            "id": str(item["id"]),
            "name": item.get("name", "Unnamed List"),
            "folder_id": None,
            "folder_name": None,
        }
        for item in data.get("lists", [])
    ]


def get_folder_lists() -> list[dict[str, Any]]:
    folders_data = get_json(
        f"/space/{CLICKUP_SPACE_ID}/folder",
        params={"archived": "false"},
    )
    results: list[dict[str, Any]] = []
    for folder in folders_data.get("folders", []):
        folder_id = str(folder["id"])
        folder_name = folder.get("name", "Unnamed Folder")
        folder_lists = folder.get("lists", [])
        if not folder_lists:
            folder_lists = get_json(
                f"/folder/{folder_id}/list",
                params={"archived": "false"},
            ).get("lists", [])
        for item in folder_lists:
            results.append(
                {
                    "id": str(item["id"]),
                    "name": item.get("name", "Unnamed List"),
                    "folder_id": folder_id,
                    "folder_name": folder_name,
                }
            )
    return results


def get_all_space_lists() -> list[dict[str, Any]]:
    unique = {
        item["id"]: item
        for item in get_folderless_lists() + get_folder_lists()
    }
    return sorted(
        unique.values(),
        key=lambda item: (
            normalize(item.get("folder_name")),
            normalize(item.get("name")),
        ),
    )


def fetch_tasks_from_list(clickup_list: dict[str, Any]) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    page = 0
    while True:
        data = get_json(
            f"/list/{clickup_list['id']}/task",
            params={
                "page": page,
                "include_closed": "true",
                "subtasks": "true",
                "include_timl": "true",
            },
        )
        page_tasks = data.get("tasks", [])
        if not page_tasks:
            break
        for task in page_tasks:
            task["_source_list"] = {
                "list_id": clickup_list["id"],
                "list_name": clickup_list["name"],
                "folder_id": clickup_list["folder_id"],
                "folder_name": clickup_list["folder_name"],
            }
        tasks.extend(page_tasks)
        page += 1
    return tasks


def merge_task_occurrence(
    existing: dict[str, Any] | None,
    occurrence: dict[str, Any],
) -> dict[str, Any]:
    """Merge repeated ClickUp task occurrences and preserve every List location."""
    if existing is None:
        merged = dict(occurrence)
        merged["_seen_in_lists"] = []
    else:
        merged = existing

    location = occurrence.get("_source_list")
    if location:
        known_ids = {
            str(item.get("list_id"))
            for item in merged["_seen_in_lists"]
        }
        if str(location.get("list_id")) not in known_ids:
            merged["_seen_in_lists"].append(location)
    return merged


def fetch_all_space_tasks(
    clickup_lists: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    unique_tasks: dict[str, dict[str, Any]] = {}
    occurrences = 0
    for index, clickup_list in enumerate(clickup_lists, start=1):
        folder_name = clickup_list.get("folder_name") or "Space root"
        LOGGER.info(
            "[%s/%s] Fetching %s / %s",
            index,
            len(clickup_lists),
            folder_name,
            clickup_list["name"],
        )
        list_tasks = fetch_tasks_from_list(clickup_list)
        occurrences += len(list_tasks)
        for task in list_tasks:
            task_id = str(task.get("id", ""))
            if task_id:
                unique_tasks[task_id] = merge_task_occurrence(
                    unique_tasks.get(task_id),
                    task,
                )
    return list(unique_tasks.values()), occurrences


def resolve_option(field: dict[str, Any], value: Any) -> str | None:
    for option in field.get("type_config", {}).get("options", []):
        if str(option.get("id")) == str(value):
            return str(option.get("name", value)).strip()
        if str(option.get("orderindex")) == str(value):
            return str(option.get("name", value)).strip()
    return None


def convert_custom_field_value(field: dict[str, Any]) -> Any:
    value = field.get("value")
    if value is None:
        return None
    resolved = resolve_option(field, value)
    if resolved:
        return resolved
    if isinstance(value, list):
        converted: list[Any] = []
        for item in value:
            resolved_item = resolve_option(field, item)
            if resolved_item:
                converted.append(resolved_item)
            elif isinstance(item, dict):
                converted.append(
                    item.get("name")
                    or item.get("label")
                    or item.get("username")
                    or item.get("email")
                    or item.get("value")
                    or item
                )
            else:
                converted.append(item)
        return converted
    if isinstance(value, dict):
        return (
            value.get("name")
            or value.get("label")
            or value.get("username")
            or value.get("email")
            or value.get("value")
            or value
        )
    return value


def get_custom_fields(task: dict[str, Any]) -> dict[str, Any]:
    return {
        normalize(field.get("name")): convert_custom_field_value(field)
        for field in task.get("custom_fields", [])
        if normalize(field.get("name"))
    }


def find_field(fields: dict[str, Any], accepted_names: set[str]) -> Any:
    for field_name in accepted_names:
        value = fields.get(normalize(field_name))
        if value is not None:
            return value
    return None


def has_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def component_matches(value: Any) -> bool:
    target = normalize(CRD_COMPONENT_VALUE)
    if isinstance(value, list):
        return any(normalize(item) == target for item in value)
    return normalize(value) == target


def classify_environment(fields: dict[str, Any]) -> str:
    value = fields.get(normalize(ENVIRONMENT_FIELD_NAME))
    values = value if isinstance(value, list) else [value]
    normalized_values = {normalize(item) for item in values if item is not None}
    if normalized_values & PRODUCTION_VALUES:
        return "production"
    if normalized_values & UAT_VALUES:
        return "uat"
    return "unknown"


def is_crd(task: dict[str, Any]) -> bool:
    fields = get_custom_fields(task)
    return component_matches(fields.get(normalize(COMPONENT_FIELD_NAME)))


def stable_record_hash(record: dict[str, Any]) -> str:
    import hashlib

    relevant = {
        "title": record["title"],
        "environment": record["environment"],
        "status": record["status"],
        "date_updated_utc": record["date_updated_utc"],
        "date_closed_utc": record["date_closed_utc"],
        "rca": record["rca"],
        "ca": record["ca"],
        "pa": record["pa"],
    }
    payload = json.dumps(relevant, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_crd_record(task: dict[str, Any]) -> dict[str, Any]:
    fields = get_custom_fields(task)
    component = fields.get(normalize(COMPONENT_FIELD_NAME))
    rca = find_field(fields, RCA_FIELD_NAMES)
    ca = find_field(fields, CA_FIELD_NAMES)
    pa = find_field(fields, PA_FIELD_NAMES)
    status = task.get("status") or {}
    home_list = task.get("list") or {}
    parent_id = task.get("parent")

    locations = task.get("_seen_in_lists", [])
    home_list_id = str(home_list.get("id", "")) or None
    primary_location = next(
        (
            location
            for location in locations
            if str(location.get("list_id")) == home_list_id
        ),
        locations[0] if locations else {},
    )

    record = {
        "task_id": str(task.get("id", "")),
        "custom_id": task.get("custom_id"),
        "title": str(task.get("name", "")),
        "url": task.get("url"),
        "environment": classify_environment(fields),
        "status": status.get("status"),
        "status_meta": {
            "name": status.get("status"),
            "category": status.get("type"),
            "color": status.get("color"),
        },
        "date_created_utc": clickup_timestamp(task.get("date_created")),
        "date_updated_utc": clickup_timestamp(task.get("date_updated")),
        "date_closed_utc": clickup_timestamp(task.get("date_closed")),
        "is_subtask": parent_id is not None,
        "parent_task_id": str(parent_id) if parent_id is not None else None,
        "location": {
            "space_id": CLICKUP_SPACE_ID,
            "space_name": CLICKUP_SPACE_NAME,
            "folder_id": primary_location.get("folder_id"),
            "folder_name": primary_location.get("folder_name"),
            "list_id": primary_location.get("list_id") or home_list_id,
            "list_name": primary_location.get("list_name") or home_list.get("name"),
        },
        "home_list": {
            "id": home_list_id,
            "name": home_list.get("name"),
        },
        "seen_in_lists": locations,
        "component": component,
        "rca": {"present": has_value(rca), "value": rca},
        "ca": {"present": has_value(ca), "value": ca},
        "pa": {"present": has_value(pa), "value": pa},
    }
    record["record_hash"] = stable_record_hash(record)
    return record


def build_crd_records(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records = [build_crd_record(task) for task in tasks if is_crd(task)]
    return sorted(
        records,
        key=lambda record: (
            record["date_created_utc"] or "",
            normalize(record["title"]),
        ),
        reverse=True,
    )


def build_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {"production": 0, "uat": 0, "unknown": 0, "total": len(records)}
    for record in records:
        summary[record["environment"]] += 1
    return summary


def completion_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for environment in ("production", "uat", "unknown"):
        group = [r for r in records if r["environment"] == environment]
        total = len(group)
        metrics: dict[str, Any] = {"count": total}
        for field in ("rca", "ca", "pa"):
            present = sum(1 for record in group if record[field]["present"])
            metrics[field] = {
                "present": present,
                "missing": total - present,
                "total": total,
                "completion_percent": round((present / total * 100), 2) if total else 0.0,
            }
        metrics["all_three_present"] = sum(
            1
            for record in group
            if record["rca"]["present"]
            and record["ca"]["present"]
            and record["pa"]["present"]
        )
        result[environment] = metrics
    return result


def build_catalogs(records: list[dict[str, Any]]) -> dict[str, Any]:
    statuses = sorted({record["status"] for record in records if record["status"]})
    locations: dict[str, dict[str, Any]] = {}
    for record in records:
        for location in record["seen_in_lists"]:
            key = str(location.get("list_id"))
            locations[key] = location
    return {
        "statuses": statuses,
        "environments": ["production", "uat", "unknown"],
        "locations": sorted(
            locations.values(),
            key=lambda item: (
                normalize(item.get("folder_name")),
                normalize(item.get("list_name")),
            ),
        ),
    }


def build_report(
    records: list[dict[str, Any]],
    clickup_lists: list[dict[str, Any]],
    task_occurrences: int,
    unique_tasks: int,
    started_at: datetime,
    completed_at: datetime,
) -> dict[str, Any]:
    summary = build_summary(records)
    return {
        "schema_version": SCHEMA_VERSION,
        "source": {
            "system": "clickup",
            "api_version": "v2",
            "space_id": CLICKUP_SPACE_ID,
            "space_name": CLICKUP_SPACE_NAME,
        },
        "generated_at": completed_at.astimezone().isoformat(),
        "sync": {
            "status": "success",
            "started_at": started_at.astimezone().isoformat(),
            "completed_at": completed_at.astimezone().isoformat(),
            "duration_seconds": round((completed_at - started_at).total_seconds(), 3),
            "lists_scanned": len(clickup_lists),
            "task_occurrences_scanned": task_occurrences,
            "unique_tasks_scanned": unique_tasks,
            "duplicates_removed": task_occurrences - unique_tasks,
        },
        "filter_definition": {
            "component_field": COMPONENT_FIELD_NAME,
            "component_value": CRD_COMPONENT_VALUE,
            "environment_field": ENVIRONMENT_FIELD_NAME,
            "production_values": sorted(PRODUCTION_VALUES),
            "uat_values": sorted(UAT_VALUES),
        },
        "output_fields": [
            "task_id", "custom_id", "title", "url", "environment", "status",
            "status_meta", "date_created_utc", "date_updated_utc", "date_closed_utc",
            "is_subtask", "parent_task_id", "location", "home_list", "seen_in_lists",
            "rca", "ca", "pa",
        ],
        "reporting_policy": {
            "timezone": "Asia/Kolkata",
            "week_definition": "Monday-Sunday",
            "date_basis": "date_created_utc",
            "week_end": "exclusive_next_monday",
            "include_closed": True,
            "store_subtasks": True,
            "include_subtasks_in_default_kpis": False,
            "deduplicate_by": "task_id",
            "missing_definition": "null_empty_or_whitespace",
        },
        "scope": {
            "folders": "all",
            "lists": "all",
            "archived_lists": False,
            "include_closed": True,
            "include_subtasks": True,
        },
        "summary": summary,
        "metrics": completion_metrics(records),
        "catalogs": build_catalogs(records),
        "diagnostics": {
            "warnings": [
                "Environment is unknown when the configured environment field is absent or unmatched."
            ],
            "unknown_environment_count": summary["unknown"],
            "subtask_count": sum(1 for record in records if record["is_subtask"]),
            "missing_custom_id_count": sum(1 for record in records if not record["custom_id"]),
        },
        # Backward-compatibility fields.
        "space": {"id": CLICKUP_SPACE_ID, "name": CLICKUP_SPACE_NAME},
        "web_issue_filter": {
            "field": COMPONENT_FIELD_NAME,
            "value": CRD_COMPONENT_VALUE,
        },
        "lists_scanned": len(clickup_lists),
        "total_web_issues": len(records),
        "issues": records,
    }


def write_json_report(report: dict[str, Any]) -> None:
    temporary_file = OUTPUT_FILE.with_suffix(OUTPUT_FILE.suffix + ".tmp")
    temporary_file.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    json.loads(temporary_file.read_text(encoding="utf-8"))
    temporary_file.replace(OUTPUT_FILE)


def postgres_dsn() -> str:
    explicit_dsn = getattr(secrets, "POSTGRES_DSN", None)
    if explicit_dsn:
        return str(explicit_dsn)
    required = ["POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"]
    missing = [name for name in required if not hasattr(secrets, name)]
    if missing:
        raise RuntimeError(
            "PostgreSQL is enabled but secrets_local.py is missing: " + ", ".join(missing)
        )
    return (
        f"host={secrets.POSTGRES_HOST} port={secrets.POSTGRES_PORT} "
        f"dbname={secrets.POSTGRES_DB} user={secrets.POSTGRES_USER} "
        f"password={secrets.POSTGRES_PASSWORD}"
    )


@contextmanager
def database_connection() -> Iterator[Any]:
    if psycopg is None:
        raise RuntimeError("Install psycopg with: pip install 'psycopg[binary]'")
    with psycopg.connect(postgres_dsn(), row_factory=dict_row) as connection:
        yield connection


def initialize_schema(connection: Any) -> None:
    with connection.cursor() as cursor:
        cursor.execute(SCHEMA_SQL)


def start_sync_run(connection: Any, started_at: datetime) -> int:
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO sync_runs (started_at, status) VALUES (%s, 'running') RETURNING id",
            (started_at,),
        )
        return int(cursor.fetchone()["id"])


def upsert_issue(cursor: Any, record: dict[str, Any], now: datetime) -> str:
    cursor.execute(
        "SELECT record_hash FROM issues WHERE task_id = %s",
        (record["task_id"],),
    )
    existing = cursor.fetchone()
    change_type = "inserted" if existing is None else (
        "unchanged" if existing["record_hash"] == record["record_hash"] else "updated"
    )

    cursor.execute(
        """
        INSERT INTO issues (
            task_id, custom_id, title, clickup_url, component, environment,
            raw_status, status_category, status_color, created_at, updated_at,
            closed_at, parent_task_id, is_subtask, is_reportable,
            home_list_id, home_list_name, rca_text, ca_text, pa_text,
            rca_present, ca_present, pa_present, first_seen_at, last_seen_at,
            source_updated_at, record_hash
        ) VALUES (
            %(task_id)s, %(custom_id)s, %(title)s, %(url)s, %(component)s,
            %(environment)s, %(status)s, %(status_category)s, %(status_color)s,
            %(created_at)s, %(updated_at)s, %(closed_at)s, %(parent_task_id)s,
            %(is_subtask)s, TRUE, %(home_list_id)s, %(home_list_name)s,
            %(rca_text)s, %(ca_text)s, %(pa_text)s, %(rca_present)s,
            %(ca_present)s, %(pa_present)s, %(now)s, %(now)s,
            %(updated_at)s, %(record_hash)s
        )
        ON CONFLICT (task_id) DO UPDATE SET
            custom_id = EXCLUDED.custom_id,
            title = EXCLUDED.title,
            clickup_url = EXCLUDED.clickup_url,
            component = EXCLUDED.component,
            environment = EXCLUDED.environment,
            raw_status = EXCLUDED.raw_status,
            status_category = EXCLUDED.status_category,
            status_color = EXCLUDED.status_color,
            created_at = EXCLUDED.created_at,
            updated_at = EXCLUDED.updated_at,
            closed_at = EXCLUDED.closed_at,
            parent_task_id = EXCLUDED.parent_task_id,
            is_subtask = EXCLUDED.is_subtask,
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
            record_hash = EXCLUDED.record_hash
        """,
        {
            "task_id": record["task_id"],
            "custom_id": record["custom_id"],
            "title": record["title"],
            "url": record["url"],
            "component": record["component"],
            "environment": record["environment"],
            "status": record["status"],
            "status_category": record["status_meta"]["category"],
            "status_color": record["status_meta"]["color"],
            "created_at": record["date_created_utc"],
            "updated_at": record["date_updated_utc"],
            "closed_at": record["date_closed_utc"],
            "parent_task_id": record["parent_task_id"],
            "is_subtask": record["is_subtask"],
            "home_list_id": record["home_list"]["id"],
            "home_list_name": record["home_list"]["name"],
            "rca_text": record["rca"]["value"],
            "ca_text": record["ca"]["value"],
            "pa_text": record["pa"]["value"],
            "rca_present": record["rca"]["present"],
            "ca_present": record["ca"]["present"],
            "pa_present": record["pa"]["present"],
            "now": now,
            "record_hash": record["record_hash"],
        },
    )
    return change_type


def replace_locations(cursor: Any, record: dict[str, Any]) -> None:
    cursor.execute("DELETE FROM issue_locations WHERE task_id = %s", (record["task_id"],))
    home_list_id = record["home_list"]["id"]
    for location in record["seen_in_lists"]:
        cursor.execute(
            """
            INSERT INTO issue_locations (
                task_id, list_id, list_name, folder_id, folder_name, is_home_location
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                record["task_id"],
                location["list_id"],
                location["list_name"],
                location.get("folder_id"),
                location.get("folder_name"),
                str(location["list_id"]) == str(home_list_id),
            ),
        )


def insert_snapshot_if_changed(
    cursor: Any,
    record: dict[str, Any],
    sync_run_id: int,
    captured_at: datetime,
) -> None:
    cursor.execute(
        """
        SELECT record_hash
        FROM issue_snapshots
        WHERE task_id = %s
        ORDER BY captured_at DESC
        LIMIT 1
        """,
        (record["task_id"],),
    )
    latest = cursor.fetchone()
    if latest and latest["record_hash"] == record["record_hash"]:
        return
    cursor.execute(
        """
        INSERT INTO issue_snapshots (
            task_id, sync_run_id, captured_at, raw_status, environment,
            rca_present, ca_present, pa_present, rca_text, ca_text, pa_text,
            record_hash
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            record["task_id"], sync_run_id, captured_at, record["status"],
            record["environment"], record["rca"]["present"],
            record["ca"]["present"], record["pa"]["present"],
            record["rca"]["value"], record["ca"]["value"],
            record["pa"]["value"], record["record_hash"],
        ),
    )


def write_to_postgres(
    records: list[dict[str, Any]],
    started_at: datetime,
    lists_scanned: int,
    task_occurrences: int,
    unique_tasks: int,
) -> dict[str, int]:
    counts = {"inserted": 0, "updated": 0, "unchanged": 0}
    now = datetime.now(timezone.utc)
    with database_connection() as connection:
        initialize_schema(connection)
        sync_run_id = start_sync_run(connection, started_at)
        try:
            with connection.cursor() as cursor:
                for record in records:
                    change_type = upsert_issue(cursor, record, now)
                    counts[change_type] += 1
                    replace_locations(cursor, record)
                    insert_snapshot_if_changed(cursor, record, sync_run_id, now)
                cursor.execute(
                    """
                    UPDATE sync_runs
                    SET completed_at = %s, status = 'success', lists_scanned = %s,
                        task_occurrences_scanned = %s, unique_tasks_scanned = %s,
                        issues_found = %s, inserted_count = %s, updated_count = %s,
                        unchanged_count = %s
                    WHERE id = %s
                    """,
                    (
                        now, lists_scanned, task_occurrences, unique_tasks,
                        len(records), counts["inserted"], counts["updated"],
                        counts["unchanged"], sync_run_id,
                    ),
                )
            connection.commit()
        except Exception as error:
            connection.rollback()
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE sync_runs
                    SET completed_at = %s, status = 'failed', error_message = %s
                    WHERE id = %s
                    """,
                    (datetime.now(timezone.utc), str(error), sync_run_id),
                )
            connection.commit()
            raise
    return counts


def main() -> None:
    started_at = datetime.now(timezone.utc)
    timer = perf_counter()
    try:
        LOGGER.info("Discovering all Lists in %s", CLICKUP_SPACE_NAME)
        clickup_lists = get_all_space_lists()
        LOGGER.info("Found %s Lists", len(clickup_lists))

        tasks, task_occurrences = fetch_all_space_tasks(clickup_lists)
        LOGGER.info(
            "Fetched %s task occurrences and %s unique tasks",
            task_occurrences,
            len(tasks),
        )

        records = build_crd_records(tasks)
        LOGGER.info("Matched %s CRD issues", len(records))

        completed_at = datetime.now(timezone.utc)
        report = build_report(
            records,
            clickup_lists,
            task_occurrences,
            len(tasks),
            started_at,
            completed_at,
        )

        if WRITE_JSON_SNAPSHOT:
            write_json_report(report)
            LOGGER.info("JSON snapshot written atomically to %s", OUTPUT_FILE.resolve())

        if WRITE_TO_POSTGRES:
            counts = write_to_postgres(
                records,
                started_at,
                len(clickup_lists),
                task_occurrences,
                len(tasks),
            )
            LOGGER.info(
                "PostgreSQL sync complete: inserted=%s updated=%s unchanged=%s",
                counts["inserted"],
                counts["updated"],
                counts["unchanged"],
            )
        else:
            LOGGER.warning(
                "PostgreSQL writing is disabled. Set CRD_WRITE_TO_POSTGRES = True "
                "in secrets_local.py when the local database is ready."
            )

        LOGGER.info("Sync finished in %.2f seconds", perf_counter() - timer)
    except (RuntimeError, requests.RequestException, OSError, ValueError) as error:
        LOGGER.exception("CRD synchronization failed: %s", error)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
