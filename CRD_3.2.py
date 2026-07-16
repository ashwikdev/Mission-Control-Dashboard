#!/usr/bin/env python3
"""Synchronize ClickUp Production/UAT Web issues to JSON and PostgreSQL.

Primary selection is based on the stable ClickUp custom-field ID for
"Issue Type - Web" and the stable option IDs for:

* External Bug - Prod
* External Bug - UAT

The Component value "Customer - Reported Defects" is retained as metadata and
as an optional validation filter. It is *not* required by default because the
Issue Type - Web field already defines the Production/UAT dashboard dataset.
This prevents a display-name difference such as:

    Customer - Reported Defects
    Customer-Reported Defects

from silently producing an empty report. Those two spellings are treated as
equivalent for component diagnostics.

The script:

* discovers every active List in the configured Space;
* asks ClickUp for only Production/UAT Web issues;
* retries transient ClickUp failures;
* resolves dropdown values by stable IDs, order indexes, or names;
* deduplicates by ClickUp task ID while retaining all observed List locations;
* records RCA/CA/PA completeness;
* stores subtasks while allowing KPI queries to exclude them by default;
* writes a validated JSON snapshot atomically;
* upserts current records into PostgreSQL;
* creates change-only issue snapshots;
* marks records no longer returned by ClickUp as non-reportable; and
* records synchronization statistics in ``sync_runs``.

Typical local command:

    python CRD_3.2.py

Useful diagnostics:

    python CRD_3.2.py --quiet-details
    python CRD_3.2.py --filter-mode split
    python CRD_3.2.py --require-crd-component
    python CRD_3.2.py --no-postgres
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any, Iterable, Iterator

import requests

try:
    import secrets_local as secrets
except ModuleNotFoundError as error:  # pragma: no cover - startup configuration
    raise RuntimeError(
        "secrets_local.py was not found. Put it beside this script and define "
        "CLICKUP_TOKEN and CLICKUP_SPACE_ID."
    ) from error

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # PostgreSQL mode remains optional for JSON-only development.
    psycopg = None
    dict_row = None


BASE_URL = "https://api.clickup.com/api/v2"
SCHEMA_VERSION = "3.2"
REQUEST_TIMEOUT_SECONDS = int(
    getattr(secrets, "CLICKUP_REQUEST_TIMEOUT_SECONDS", 45)
)
MAX_RETRIES = int(getattr(secrets, "CLICKUP_MAX_RETRIES", 4))
DEFAULT_REPORTING_TIMEZONE = "Asia/Kolkata"

CLICKUP_TOKEN = str(
    getattr(secrets, "CLICKUP_TOKEN", getattr(secrets, "CLICKUP_API_KEY", ""))
).strip()
CLICKUP_SPACE_ID = str(getattr(secrets, "CLICKUP_SPACE_ID", "")).strip()
CLICKUP_SPACE_NAME = str(
    getattr(secrets, "CLICKUP_SPACE_NAME", "NVT Groups")
).strip()

if not CLICKUP_TOKEN:
    raise RuntimeError("secrets_local.py must define a non-empty CLICKUP_TOKEN.")
if not CLICKUP_SPACE_ID:
    raise RuntimeError("secrets_local.py must define a non-empty CLICKUP_SPACE_ID.")

# Stable Web-issue field and option IDs learned from the working extractor.
ISSUE_TYPE_FIELD_ID = str(
    getattr(
        secrets,
        "CLICKUP_ISSUE_TYPE_FIELD_ID",
        "76fbcbde-d674-45ec-9ac8-b97909995ea9",
    )
)
ISSUE_TYPE_FIELD_NAME = str(
    getattr(secrets, "CLICKUP_ISSUE_TYPE_FIELD_NAME", "Issue Type - Web")
)

PROD_OPTION_ID = str(
    getattr(
        secrets,
        "CLICKUP_PROD_OPTION_ID",
        "824ebadf-4232-4dc7-b85f-87557b75e126",
    )
)
PROD_OPTION_NAME = str(
    getattr(secrets, "CLICKUP_PROD_OPTION_NAME", "External Bug - Prod")
)

UAT_OPTION_ID = str(
    getattr(
        secrets,
        "CLICKUP_UAT_OPTION_ID",
        "69dca4b8-1b42-4573-9b0b-1b4a203bc073",
    )
)
UAT_OPTION_NAME = str(
    getattr(secrets, "CLICKUP_UAT_OPTION_NAME", "External Bug - UAT")
)

ISSUE_TYPES: dict[str, dict[str, str]] = {
    "production": {
        "option_id": PROD_OPTION_ID,
        "name": PROD_OPTION_NAME,
    },
    "uat": {
        "option_id": UAT_OPTION_ID,
        "name": UAT_OPTION_NAME,
    },
}

# Stable RCA/CA/PA IDs with name fallbacks.
RCA_FIELD_ID = str(
    getattr(
        secrets,
        "CLICKUP_RCA_FIELD_ID",
        "ae3c7beb-b9db-4236-a8eb-2334562eb89c",
    )
)
RCA_FIELD_NAME = str(getattr(secrets, "CLICKUP_RCA_FIELD_NAME", "RCA"))
CA_FIELD_ID = str(
    getattr(
        secrets,
        "CLICKUP_CA_FIELD_ID",
        "41fbd0c8-6efa-41c1-acde-c3dd3cdb1498",
    )
)
CA_FIELD_NAME = str(getattr(secrets, "CLICKUP_CA_FIELD_NAME", "CA"))
PA_FIELD_ID = str(
    getattr(
        secrets,
        "CLICKUP_PA_FIELD_ID",
        "2629e4a5-26b4-422b-84e4-40aaf111edaf",
    )
)
PA_FIELD_NAME = str(getattr(secrets, "CLICKUP_PA_FIELD_NAME", "PA"))

# Component is a secondary diagnostic or optional strict filter.
COMPONENT_FIELD_ID_VALUE = getattr(secrets, "CLICKUP_COMPONENT_FIELD_ID", None)
COMPONENT_FIELD_ID = (
    str(COMPONENT_FIELD_ID_VALUE).strip()
    if COMPONENT_FIELD_ID_VALUE is not None
    else ""
)
COMPONENT_FIELD_NAME = str(
    getattr(secrets, "CLICKUP_COMPONENT_FIELD_NAME", "Component")
)
CRD_COMPONENT_VALUE = str(
    getattr(
        secrets,
        "CLICKUP_CRD_COMPONENT_VALUE",
        "Customer - Reported Defects",
    )
)
REQUIRE_CRD_COMPONENT_DEFAULT = bool(
    getattr(secrets, "CLICKUP_REQUIRE_CRD_COMPONENT", False)
)

OUTPUT_FILE = Path(
    getattr(
        secrets,
        "CRD_JSON_OUTPUT_FILE",
        getattr(
            secrets,
            "CLICKUP_OUTPUT_FILE",
            "clickup_web_issues_report.json",
        ),
    )
)
REPORTING_TIMEZONE = str(
    getattr(
        secrets,
        "CLICKUP_TIMEZONE",
        getattr(secrets, "CRD_REPORTING_TIMEZONE", DEFAULT_REPORTING_TIMEZONE),
    )
)
WRITE_JSON_SNAPSHOT_DEFAULT = bool(
    getattr(secrets, "CRD_WRITE_JSON_SNAPSHOT", True)
)
WRITE_TO_POSTGRES_DEFAULT = bool(
    getattr(secrets, "CRD_WRITE_TO_POSTGRES", False)
)
INCLUDE_SUBTASKS_DEFAULT = bool(
    getattr(secrets, "CRD_INCLUDE_SUBTASKS", True)
)
ALLOW_EMPTY_SYNC_DEFAULT = bool(
    getattr(secrets, "CRD_ALLOW_EMPTY_SYNC", False)
)
FILTER_MODE_DEFAULT = str(
    getattr(secrets, "CLICKUP_FILTER_MODE", "split")
).strip().lower()
if FILTER_MODE_DEFAULT not in {"auto", "combined", "split"}:
    FILTER_MODE_DEFAULT = "split"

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

ALTER TABLE sync_runs
    ADD COLUMN IF NOT EXISTS api_get_requests INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sync_runs
    ADD COLUMN IF NOT EXISTS production_issues_found INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sync_runs
    ADD COLUMN IF NOT EXISTS uat_issues_found INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sync_runs
    ADD COLUMN IF NOT EXISTS deactivated_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sync_runs
    ADD COLUMN IF NOT EXISTS component_match_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sync_runs
    ADD COLUMN IF NOT EXISTS component_mismatch_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sync_runs
    ADD COLUMN IF NOT EXISTS component_missing_count INTEGER NOT NULL DEFAULT 0;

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

ALTER TABLE issues
    ADD COLUMN IF NOT EXISTS source_space_id TEXT;
ALTER TABLE issues
    ADD COLUMN IF NOT EXISTS issue_type_field_id TEXT;
ALTER TABLE issues
    ADD COLUMN IF NOT EXISTS issue_type_option_id TEXT;
ALTER TABLE issues
    ADD COLUMN IF NOT EXISTS issue_type_name TEXT;
ALTER TABLE issues
    ADD COLUMN IF NOT EXISTS component_matches_crd BOOLEAN;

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
CREATE INDEX IF NOT EXISTS idx_issues_reportable_environment_created
    ON issues(is_reportable, environment, created_at);
CREATE INDEX IF NOT EXISTS idx_issues_status ON issues(raw_status);
CREATE INDEX IF NOT EXISTS idx_issues_custom_id ON issues(custom_id);
CREATE INDEX IF NOT EXISTS idx_issues_parent_task ON issues(parent_task_id);
CREATE INDEX IF NOT EXISTS idx_issues_reportable_subtask
    ON issues(is_reportable, is_subtask);
CREATE INDEX IF NOT EXISTS idx_issues_rca_present ON issues(rca_present);
CREATE INDEX IF NOT EXISTS idx_issues_ca_present ON issues(ca_present);
CREATE INDEX IF NOT EXISTS idx_issues_pa_present ON issues(pa_present);
CREATE INDEX IF NOT EXISTS idx_issue_locations_folder ON issue_locations(folder_id);
CREATE INDEX IF NOT EXISTS idx_issue_locations_list ON issue_locations(list_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_task_captured
    ON issue_snapshots(task_id, captured_at DESC);
"""


class ClickUpAPIError(RuntimeError):
    """Raised when ClickUp returns an unsuccessful or invalid response."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        url: str | None = None,
        response_text: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.url = url
        self.response_text = response_text


@dataclass(frozen=True)
class ListLocation:
    """A ClickUp List and its containing Folder, when applicable."""

    list_id: str
    list_name: str
    folder_id: str | None
    folder_name: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "list_id": self.list_id,
            "list_name": self.list_name,
            "folder_id": self.folder_id,
            "folder_name": self.folder_name,
        }


def configure_logging() -> logging.Logger:
    """Configure development console progress and production file logging."""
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

    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    return logger


LOGGER = configure_logging()


class OutputFileLock:
    """Prevent simultaneous local refresh processes from writing one snapshot."""

    def __init__(self, output_path: Path) -> None:
        resolved = output_path.expanduser().resolve()
        self.path = resolved.with_name(f".{resolved.name}.lock")
        self.file_descriptor: int | None = None

    def __enter__(self) -> "OutputFileLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._remove_stale_lock_if_safe()
        try:
            self.file_descriptor = os.open(
                str(self.path),
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
        except FileExistsError as error:
            raise RuntimeError(
                "Another ClickUp refresh appears to be running. "
                f"Lock file: {self.path}"
            ) from error

        payload = {"pid": os.getpid(), "started_at": utc_now_iso()}
        os.write(
            self.file_descriptor,
            (json.dumps(payload) + "\n").encode("utf-8"),
        )
        os.fsync(self.file_descriptor)
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        if self.file_descriptor is not None:
            os.close(self.file_descriptor)
            self.file_descriptor = None
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass

    def _remove_stale_lock_if_safe(self) -> None:
        if not self.path.exists():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            pid = int(payload.get("pid"))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pid = -1
        if pid > 0 and process_is_running(pid):
            return
        try:
            self.path.unlink()
        except OSError:
            return


class ClickUpClient:
    """Retry-aware wrapper around ClickUp GET requests."""

    def __init__(self, api_key: str) -> None:
        self.request_count = 0
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": api_key,
                "Accept": "application/json",
                "User-Agent": "crd-web-issues-dashboard-sync/3.2",
            }
        )

    def get_json(
        self,
        endpoint: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{BASE_URL}{endpoint}"
        last_error: Exception | None = None

        for attempt in range(MAX_RETRIES):
            try:
                self.request_count += 1
                response = self.session.get(
                    url,
                    params=params,
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
            except requests.RequestException as error:
                last_error = error
                if attempt == MAX_RETRIES - 1:
                    raise ClickUpAPIError(
                        f"Could not reach ClickUp after {MAX_RETRIES} attempts: {error}",
                        url=url,
                    ) from error
                time.sleep(2**attempt)
                continue

            if response.status_code == 429:
                if attempt == MAX_RETRIES - 1:
                    raise self._build_http_error(response)
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = (
                        max(float(retry_after), 1.0)
                        if retry_after
                        else 2**attempt
                    )
                except ValueError:
                    delay = 2**attempt
                time.sleep(delay)
                continue

            if 500 <= response.status_code < 600:
                if attempt == MAX_RETRIES - 1:
                    raise self._build_http_error(response)
                time.sleep(2**attempt)
                continue

            if not response.ok:
                raise self._build_http_error(response)

            try:
                payload = response.json()
            except ValueError as error:
                raise ClickUpAPIError(
                    "ClickUp returned a non-JSON response.",
                    status_code=response.status_code,
                    url=response.url,
                    response_text=response.text[:2000],
                ) from error

            if not isinstance(payload, dict):
                raise ClickUpAPIError(
                    "ClickUp returned an unexpected JSON value.",
                    status_code=response.status_code,
                    url=response.url,
                    response_text=response.text[:2000],
                )
            return payload

        raise ClickUpAPIError(f"ClickUp request failed: {last_error}", url=url)

    @staticmethod
    def _build_http_error(response: requests.Response) -> ClickUpAPIError:
        response_text = response.text.strip()
        return ClickUpAPIError(
            "ClickUp request failed.\n"
            f"Status: {response.status_code}\n"
            f"URL: {response.url}\n"
            f"Response: {response_text[:4000]}",
            status_code=response.status_code,
            url=response.url,
            response_text=response_text,
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Synchronize ClickUp External Bug - Prod/UAT Web issues into "
            "canonical JSON and PostgreSQL."
        )
    )
    parser.add_argument("--output", default=None, help="One-run JSON path override.")
    parser.add_argument(
        "--filter-mode",
        choices=("auto", "combined", "split"),
        default=FILTER_MODE_DEFAULT,
        help=(
            "ClickUp dropdown-filter strategy. auto tries a combined option "
            "filter and falls back to split Prod/UAT requests when rejected."
        ),
    )

    subtask_group = parser.add_mutually_exclusive_group()
    subtask_group.add_argument(
        "--include-subtasks",
        dest="include_subtasks",
        action="store_true",
        help="Store matching subtasks.",
    )
    subtask_group.add_argument(
        "--exclude-subtasks",
        dest="include_subtasks",
        action="store_false",
        help="Skip matching subtasks during synchronization.",
    )
    parser.set_defaults(include_subtasks=None)

    component_group = parser.add_mutually_exclusive_group()
    component_group.add_argument(
        "--require-crd-component",
        dest="require_component",
        action="store_true",
        help=(
            "Require Component to match Customer - Reported Defects in addition "
            "to the Prod/UAT Web-issue field."
        ),
    )
    component_group.add_argument(
        "--ignore-crd-component",
        dest="require_component",
        action="store_false",
        help="Use Component only as diagnostic metadata (recommended default).",
    )
    parser.set_defaults(require_component=None)

    parser.add_argument(
        "--quiet-details",
        action="store_true",
        help="Print summary metrics without every issue title.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Include field-resolution diagnostics in JSON records.",
    )
    parser.add_argument(
        "--allow-empty",
        action="store_true",
        help=(
            "Allow a successful zero-record sync. Disabled by default to avoid "
            "deactivating valid database rows after a bad filter configuration."
        ),
    )
    parser.add_argument(
        "--no-json",
        action="store_true",
        help="Do not write the JSON snapshot for this run.",
    )
    parser.add_argument(
        "--no-postgres",
        action="store_true",
        help="Do not write to PostgreSQL for this run.",
    )
    return parser.parse_args()


def process_is_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().isoformat()


def normalize(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().casefold()


def normalized_label(value: Any) -> str:
    """Normalize punctuation/spacing while retaining semantic letters/digits."""
    return "".join(character for character in normalize(value) if character.isalnum())


def clean_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    text = str(value).strip()
    return text or None


def raw_value_is_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def timestamp_ms_to_utc(value: Any) -> str | None:
    if value in (None, ""):
        return None
    try:
        return datetime.fromtimestamp(
            int(value) / 1000,
            tz=timezone.utc,
        ).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def safe_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def discover_lists(
    client: ClickUpClient,
    space_id: str,
) -> list[ListLocation]:
    """Discover all active root Lists and Lists contained in Folders."""
    unique: dict[str, ListLocation] = {}

    root_data = client.get_json(
        f"/space/{space_id}/list",
        params={"archived": "false"},
    )
    for item in root_data.get("lists", []):
        if not isinstance(item, dict):
            continue
        list_id = str(item.get("id", "")).strip()
        if not list_id:
            continue
        unique[list_id] = ListLocation(
            list_id=list_id,
            list_name=str(item.get("name") or "Unnamed List"),
            folder_id=None,
            folder_name=None,
        )

    folder_data = client.get_json(
        f"/space/{space_id}/folder",
        params={"archived": "false"},
    )
    for folder in folder_data.get("folders", []):
        if not isinstance(folder, dict):
            continue
        folder_id = str(folder.get("id", "")).strip()
        if not folder_id:
            continue
        folder_name = str(folder.get("name") or "Unnamed Folder")

        folder_lists = folder.get("lists", [])
        if not folder_lists:
            folder_lists = client.get_json(
                f"/folder/{folder_id}/list",
                params={"archived": "false"},
            ).get("lists", [])

        for item in folder_lists:
            if not isinstance(item, dict):
                continue
            list_id = str(item.get("id", "")).strip()
            if not list_id:
                continue
            unique[list_id] = ListLocation(
                list_id=list_id,
                list_name=str(item.get("name") or "Unnamed List"),
                folder_id=folder_id,
                folder_name=folder_name,
            )

    return sorted(
        unique.values(),
        key=lambda location: (
            normalize(location.folder_name or ""),
            normalize(location.list_name),
            location.list_id,
        ),
    )


def build_combined_custom_field_filter() -> str:
    return json.dumps(
        [
            {
                "field_id": ISSUE_TYPE_FIELD_ID,
                "operator": "=",
                "value": [PROD_OPTION_ID, UAT_OPTION_ID],
            }
        ],
        separators=(",", ":"),
    )


def build_single_custom_field_filter(option_id: str) -> str:
    return json.dumps(
        [
            {
                "field_id": ISSUE_TYPE_FIELD_ID,
                "operator": "=",
                "value": option_id,
            }
        ],
        separators=(",", ":"),
    )


def fetch_tasks_with_filter(
    client: ClickUpClient,
    location: ListLocation,
    filter_json: str,
    *,
    include_subtasks: bool,
) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    page = 0
    while True:
        data = client.get_json(
            f"/list/{location.list_id}/task",
            params={
                "page": page,
                "include_closed": "true",
                "subtasks": "true" if include_subtasks else "false",
                "include_timl": "true",
                "custom_fields": filter_json,
            },
        )
        page_tasks = data.get("tasks", [])
        if not isinstance(page_tasks, list):
            raise ClickUpAPIError(
                f"Unexpected tasks payload for List {location.list_id}."
            )
        if not page_tasks:
            break
        tasks.extend(task for task in page_tasks if isinstance(task, dict))
        page += 1
    return tasks


def fetch_split_option_tasks(
    client: ClickUpClient,
    location: ListLocation,
    *,
    include_subtasks: bool,
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    anonymous: list[dict[str, Any]] = []
    for config in ISSUE_TYPES.values():
        tasks = fetch_tasks_with_filter(
            client,
            location,
            build_single_custom_field_filter(config["option_id"]),
            include_subtasks=include_subtasks,
        )
        for task in tasks:
            task_id = str(task.get("id", "")).strip()
            if task_id:
                merged[task_id] = merge_task_occurrences(
                    merged.get(task_id),
                    task,
                )
            else:
                anonymous.append(task)
    return list(merged.values()) + anonymous


def fetch_tasks_from_list(
    client: ClickUpClient,
    location: ListLocation,
    *,
    include_subtasks: bool,
    filter_mode: str,
) -> tuple[list[dict[str, Any]], str]:
    if filter_mode == "split":
        return (
            fetch_split_option_tasks(
                client,
                location,
                include_subtasks=include_subtasks,
            ),
            "split-options",
        )

    try:
        tasks = fetch_tasks_with_filter(
            client,
            location,
            build_combined_custom_field_filter(),
            include_subtasks=include_subtasks,
        )
        return tasks, "combined-option-array"
    except ClickUpAPIError as error:
        if filter_mode == "combined" or error.status_code not in {400, 422}:
            raise
        LOGGER.warning(
            "Combined dropdown filter rejected for %s; retrying Prod/UAT separately",
            location.list_name,
        )
        return (
            fetch_split_option_tasks(
                client,
                location,
                include_subtasks=include_subtasks,
            ),
            "split-options-fallback",
        )


def find_custom_field(
    task: dict[str, Any],
    field_id: str,
    *,
    fallback_names: Iterable[str] = (),
) -> dict[str, Any] | None:
    fields = task.get("custom_fields", [])
    if not isinstance(fields, list):
        return None

    if field_id:
        for field in fields:
            if isinstance(field, dict) and str(field.get("id", "")) == field_id:
                return field

    accepted_names = {normalize(name) for name in fallback_names}
    if accepted_names:
        for field in fields:
            if isinstance(field, dict) and normalize(field.get("name")) in accepted_names:
                return field
    return None


def option_display_name(option: dict[str, Any]) -> str:
    return str(option.get("name") or option.get("label") or "").strip()


def selected_value_candidates(selected: Any) -> tuple[list[Any], str | None]:
    if isinstance(selected, dict):
        candidates = [
            selected.get("id"),
            selected.get("value"),
            selected.get("orderindex"),
        ]
        name = selected.get("name") or selected.get("label")
        return [item for item in candidates if item is not None], clean_text(name)
    return [selected], None


def resolve_selected_dropdown_options(
    field: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Resolve one or multiple dropdown values to visible option metadata."""
    if not field:
        return []
    value = field.get("value")
    if value is None:
        return []

    options = field.get("type_config", {}).get("options", [])
    if not isinstance(options, list):
        options = []

    selected_values = value if isinstance(value, list) else [value]
    resolved_results: list[dict[str, Any]] = []

    for selected in selected_values:
        candidates, selected_name = selected_value_candidates(selected)
        resolved: dict[str, Any] | None = None

        for index, option in enumerate(options):
            if not isinstance(option, dict):
                continue
            option_id = option.get("id")
            option_order = option.get("orderindex")
            option_name = option_display_name(option)
            matched_by: str | None = None

            for candidate in candidates:
                if option_id is not None and str(candidate) == str(option_id):
                    matched_by = "option_id"
                    break
                if option_order is not None and str(candidate) == str(option_order):
                    matched_by = "orderindex"
                    break
                if isinstance(candidate, int) and candidate == index:
                    matched_by = "array_index"
                    break

            if (
                matched_by is None
                and selected_name
                and normalize(selected_name) == normalize(option_name)
            ):
                matched_by = "display_name"

            if matched_by:
                resolved = {
                    "id": str(option_id) if option_id is not None else None,
                    "orderindex": option_order,
                    "name": option_name,
                    "matched_by": matched_by,
                    "raw_value": value,
                }
                break

        if resolved is None:
            for candidate in candidates:
                candidate_text = str(candidate)
                if candidate_text == PROD_OPTION_ID:
                    resolved = {
                        "id": PROD_OPTION_ID,
                        "orderindex": None,
                        "name": PROD_OPTION_NAME,
                        "matched_by": "known_option_id",
                        "raw_value": value,
                    }
                    break
                if candidate_text == UAT_OPTION_ID:
                    resolved = {
                        "id": UAT_OPTION_ID,
                        "orderindex": None,
                        "name": UAT_OPTION_NAME,
                        "matched_by": "known_option_id",
                        "raw_value": value,
                    }
                    break

        if resolved is None and selected_name:
            resolved = {
                "id": None,
                "orderindex": None,
                "name": selected_name,
                "matched_by": "unlisted_display_name",
                "raw_value": value,
            }

        if resolved is None:
            resolved = {
                "id": None,
                "orderindex": None,
                "name": clean_text(selected) or "",
                "matched_by": "unresolved",
                "raw_value": value,
            }

        resolved_results.append(resolved)

    return resolved_results


def resolve_selected_dropdown_option(
    field: dict[str, Any] | None,
) -> dict[str, Any] | None:
    options = resolve_selected_dropdown_options(field)
    return options[0] if options else None


def custom_field_readable_value(field: dict[str, Any] | None) -> Any:
    if not field:
        return None
    value = field.get("value")
    if value is None:
        return None

    resolved_options = resolve_selected_dropdown_options(field)
    resolved_names = [
        item.get("name")
        for item in resolved_options
        if clean_text(item.get("name"))
    ]
    if resolved_names:
        return resolved_names if isinstance(value, list) else resolved_names[0]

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


def classify_issue(
    task: dict[str, Any],
) -> tuple[str | None, dict[str, Any] | None]:
    field = find_custom_field(
        task,
        ISSUE_TYPE_FIELD_ID,
        fallback_names=(ISSUE_TYPE_FIELD_NAME,),
    )
    selected = resolve_selected_dropdown_option(field)
    if not selected:
        return None, None

    selected_id = str(selected.get("id") or "")
    selected_name = normalize(selected.get("name"))
    if selected_id == PROD_OPTION_ID or selected_name == normalize(PROD_OPTION_NAME):
        return "production", selected
    if selected_id == UAT_OPTION_ID or selected_name == normalize(UAT_OPTION_NAME):
        return "uat", selected
    return None, selected


def get_text_custom_field(
    task: dict[str, Any],
    field_id: str,
    field_name: str,
) -> str | None:
    field = find_custom_field(
        task,
        field_id,
        fallback_names=(field_name,),
    )
    if not field:
        return None
    return clean_text(field.get("value"))


def component_value_and_match(task: dict[str, Any]) -> tuple[Any, bool | None]:
    field = find_custom_field(
        task,
        COMPONENT_FIELD_ID,
        fallback_names=(COMPONENT_FIELD_NAME,),
    )
    value = custom_field_readable_value(field)
    if not raw_value_is_present(value):
        return None, None

    values = value if isinstance(value, list) else [value]
    expected = normalized_label(CRD_COMPONENT_VALUE)
    matches = any(normalized_label(item) == expected for item in values)
    return value, matches


def extract_parent_id(task: dict[str, Any]) -> str | None:
    parent = task.get("parent")
    if parent in (None, ""):
        return None
    if isinstance(parent, dict):
        parent = parent.get("id") or parent.get("task_id")
    if parent in (None, ""):
        return None
    return str(parent)


def task_home_list(task: dict[str, Any]) -> dict[str, Any]:
    home = task.get("list")
    if not isinstance(home, dict):
        return {"id": None, "name": None}
    return {
        "id": str(home.get("id")) if home.get("id") is not None else None,
        "name": home.get("name"),
    }


def status_metadata(task: dict[str, Any]) -> dict[str, Any]:
    raw_status = task.get("status")
    if isinstance(raw_status, dict):
        name = raw_status.get("status") or raw_status.get("name")
        raw_type = raw_status.get("type")
        normalized_type = normalize(raw_type)
        if normalized_type in {"closed", "done", "complete", "completed"}:
            category = "completed"
        elif normalized_type in {"open", "unstarted", "new"}:
            category = "open"
        elif normalized_type:
            category = normalized_type
        else:
            category = "unknown"
        return {
            "name": name,
            "category": category,
            "raw_type": raw_type,
            "color": raw_status.get("color"),
            "orderindex": raw_status.get("orderindex"),
        }

    name = clean_text(raw_status)
    return {
        "name": name,
        "category": "unknown",
        "raw_type": None,
        "color": None,
        "orderindex": None,
    }


def extract_assignees(task: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    assignees = task.get("assignees", [])
    if not isinstance(assignees, list):
        return result
    for assignee in assignees:
        if not isinstance(assignee, dict):
            continue
        result.append(
            {
                "id": str(assignee.get("id"))
                if assignee.get("id") is not None
                else None,
                "username": assignee.get("username"),
                "email": assignee.get("email"),
                "color": assignee.get("color"),
                "initials": assignee.get("initials"),
            }
        )
    return result


def extract_priority(task: dict[str, Any]) -> dict[str, Any] | None:
    priority = task.get("priority")
    if not isinstance(priority, dict):
        return None
    return {
        "id": str(priority.get("id")) if priority.get("id") is not None else None,
        "name": priority.get("priority") or priority.get("name"),
        "color": priority.get("color"),
        "orderindex": priority.get("orderindex"),
    }


def extract_tags(task: dict[str, Any]) -> list[str]:
    tags = task.get("tags", [])
    if not isinstance(tags, list):
        return []
    names = {
        str(tag.get("name")).strip()
        for tag in tags
        if isinstance(tag, dict) and tag.get("name")
    }
    return sorted(names, key=normalize)


def primary_location(
    home_list: dict[str, Any],
    seen_in_lists: list[ListLocation],
) -> dict[str, Any]:
    home_id = str(home_list.get("id") or "")
    for location in seen_in_lists:
        if home_id and location.list_id == home_id:
            return location.as_dict()
    if seen_in_lists:
        return seen_in_lists[0].as_dict()
    return {
        "list_id": home_list.get("id"),
        "list_name": home_list.get("name"),
        "folder_id": None,
        "folder_name": None,
    }


def merge_task_occurrences(
    existing: dict[str, Any] | None,
    incoming: dict[str, Any],
) -> dict[str, Any]:
    """Merge duplicate payloads while retaining the richer custom-field set."""
    if existing is None:
        return dict(incoming)

    existing_updated = safe_int(existing.get("date_updated")) or 0
    incoming_updated = safe_int(incoming.get("date_updated")) or 0

    existing_fields = existing.get("custom_fields", [])
    incoming_fields = incoming.get("custom_fields", [])
    existing_field_count = (
        len(existing_fields) if isinstance(existing_fields, list) else 0
    )
    incoming_field_count = (
        len(incoming_fields) if isinstance(incoming_fields, list) else 0
    )

    if (incoming_updated, incoming_field_count) >= (
        existing_updated,
        existing_field_count,
    ):
        merged = dict(incoming)
        secondary = existing
    else:
        merged = dict(existing)
        secondary = incoming

    fields_by_key: dict[str, dict[str, Any]] = {}
    for source in (secondary, merged):
        custom_fields = source.get("custom_fields", [])
        if not isinstance(custom_fields, list):
            continue
        for field in custom_fields:
            if not isinstance(field, dict):
                continue
            key = str(field.get("id") or normalize(field.get("name")))
            if not key:
                continue
            previous = fields_by_key.get(key)
            if previous is None or raw_value_is_present(field.get("value")):
                fields_by_key[key] = field

    if fields_by_key:
        merged["custom_fields"] = list(fields_by_key.values())

    for key, value in secondary.items():
        if merged.get(key) in (None, "", [], {}):
            merged[key] = value
    return merged


def deduplicate_locations(
    locations: Iterable[ListLocation],
) -> list[ListLocation]:
    unique: dict[tuple[str, str | None], ListLocation] = {}
    for location in locations:
        unique[(location.list_id, location.folder_id)] = location
    return sorted(
        unique.values(),
        key=lambda item: (
            normalize(item.folder_name or ""),
            normalize(item.list_name),
            item.list_id,
        ),
    )


def stable_record_hash(record: dict[str, Any]) -> str:
    relevant = {
        "title": record["title"],
        "custom_id": record.get("custom_id"),
        "environment": record["environment"],
        "issue_type": record["issue_type"],
        "component": record.get("component"),
        "component_matches_crd": record.get("component_matches_crd"),
        "status": record["status"],
        "date_updated_utc": record["date_updated_utc"],
        "date_closed_utc": record["date_closed_utc"],
        "parent_task_id": record["parent_task_id"],
        "rca": record["rca"],
        "ca": record["ca"],
        "pa": record["pa"],
    }
    payload = json.dumps(relevant, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_issue_record(
    task: dict[str, Any],
    issue_key: str,
    selected_option: dict[str, Any] | None,
    seen_in_lists: list[ListLocation],
    *,
    debug: bool,
) -> dict[str, Any]:
    rca = get_text_custom_field(task, RCA_FIELD_ID, RCA_FIELD_NAME)
    ca = get_text_custom_field(task, CA_FIELD_ID, CA_FIELD_NAME)
    pa = get_text_custom_field(task, PA_FIELD_ID, PA_FIELD_NAME)
    component, component_matches_crd = component_value_and_match(task)

    parent_task_id = extract_parent_id(task)
    home_list = task_home_list(task)
    status_meta = status_metadata(task)
    location = primary_location(home_list, seen_in_lists)

    missing_actions = [
        label
        for label, value in (("rca", rca), ("ca", ca), ("pa", pa))
        if not raw_value_is_present(value)
    ]

    record: dict[str, Any] = {
        "task_id": str(task.get("id", "")),
        "custom_id": task.get("custom_id"),
        "title": str(task.get("name") or ""),
        "url": task.get("url"),
        "environment": issue_key,
        "issue_type": {
            "key": issue_key,
            "field_id": ISSUE_TYPE_FIELD_ID,
            "field_name": ISSUE_TYPE_FIELD_NAME,
            "option_id": ISSUE_TYPES[issue_key]["option_id"],
            "name": ISSUE_TYPES[issue_key]["name"],
        },
        "component": component,
        "component_matches_crd": component_matches_crd,
        "status": status_meta.get("name"),
        "status_meta": status_meta,
        "date_created_utc": timestamp_ms_to_utc(task.get("date_created")),
        "date_updated_utc": timestamp_ms_to_utc(task.get("date_updated")),
        "date_closed_utc": timestamp_ms_to_utc(task.get("date_closed")),
        "date_done_utc": timestamp_ms_to_utc(task.get("date_done")),
        "start_date_utc": timestamp_ms_to_utc(task.get("start_date")),
        "due_date_utc": timestamp_ms_to_utc(task.get("due_date")),
        "home_list": home_list,
        "location": {
            "space_id": CLICKUP_SPACE_ID,
            "space_name": CLICKUP_SPACE_NAME,
            **location,
        },
        "seen_in_lists": [item.as_dict() for item in seen_in_lists],
        "parent_task_id": parent_task_id,
        "is_subtask": parent_task_id is not None,
        "assignees": extract_assignees(task),
        "priority": extract_priority(task),
        "tags": extract_tags(task),
        "archived": bool(task.get("archived", False)),
        "time_estimate_ms": safe_int(task.get("time_estimate")),
        "time_spent_ms": safe_int(task.get("time_spent")),
        "rca": {"present": raw_value_is_present(rca), "value": rca},
        "ca": {"present": raw_value_is_present(ca), "value": ca},
        "pa": {"present": raw_value_is_present(pa), "value": pa},
        "all_actions_present": not missing_actions,
        "missing_actions": missing_actions,
    }

    if debug:
        record["debug"] = {
            "resolved_issue_option": selected_option,
            "component_expected": CRD_COMPONENT_VALUE,
            "component_normalized_expected": normalized_label(CRD_COMPONENT_VALUE),
            "component_normalized_actual": (
                [normalized_label(item) for item in component]
                if isinstance(component, list)
                else normalized_label(component)
            ),
        }

    record["record_hash"] = stable_record_hash(record)
    return record


def collect_issues(
    client: ClickUpClient,
    lists: list[ListLocation],
    *,
    include_subtasks: bool,
    filter_mode: str,
    require_component: bool,
    debug: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch, classify, deduplicate, and optionally component-filter issues."""
    task_store: dict[str, dict[str, Any]] = {}
    task_issue_key: dict[str, str] = {}
    task_selected_option: dict[str, dict[str, Any] | None] = {}
    task_locations: dict[str, list[ListLocation]] = {}

    raw_occurrences = 0
    resolved_occurrences = 0
    occurrences_without_task_id = 0
    unresolved_issue_type_occurrences = 0
    subtasks_excluded = 0
    conflicting_type_occurrences = 0
    resolved_occurrences_by_type: Counter[str] = Counter()
    filter_modes: Counter[str] = Counter()

    for index, location in enumerate(lists, start=1):
        display_location = (
            f"{location.folder_name} / {location.list_name}"
            if location.folder_name
            else f"Space root / {location.list_name}"
        )
        LOGGER.info("[%s/%s] Fetching %s", index, len(lists), display_location)

        page_tasks, used_filter_mode = fetch_tasks_from_list(
            client,
            location,
            include_subtasks=include_subtasks,
            filter_mode=filter_mode,
        )
        filter_modes[used_filter_mode] += 1

        for task in page_tasks:
            raw_occurrences += 1
            parent_task_id = extract_parent_id(task)
            if parent_task_id is not None and not include_subtasks:
                subtasks_excluded += 1
                continue

            task_id = str(task.get("id", "")).strip()
            if not task_id:
                occurrences_without_task_id += 1
                continue

            resolved_key, selected_option = classify_issue(task)
            if resolved_key is None:
                unresolved_issue_type_occurrences += 1
                continue

            resolved_occurrences += 1
            resolved_occurrences_by_type[resolved_key] += 1

            existing_key = task_issue_key.get(task_id)
            if existing_key and existing_key != resolved_key:
                conflicting_type_occurrences += 1
                resolved_key = existing_key

            task_store[task_id] = merge_task_occurrences(
                task_store.get(task_id),
                task,
            )
            task_issue_key.setdefault(task_id, resolved_key)
            task_selected_option.setdefault(task_id, selected_option)
            task_locations.setdefault(task_id, []).append(location)

    records: list[dict[str, Any]] = []
    component_counts: Counter[str] = Counter()
    component_strict_exclusions = 0

    for task_id, task in task_store.items():
        issue_key = task_issue_key[task_id]
        record = build_issue_record(
            task,
            issue_key,
            task_selected_option.get(task_id),
            deduplicate_locations(task_locations.get(task_id, [])),
            debug=debug,
        )

        component_match = record.get("component_matches_crd")
        if component_match is True:
            component_counts["match"] += 1
        elif component_match is False:
            component_counts["mismatch"] += 1
        else:
            component_counts["missing"] += 1

        if require_component and component_match is not True:
            component_strict_exclusions += 1
            continue
        records.append(record)

    records.sort(
        key=lambda item: (
            item.get("date_created_utc") or "",
            item.get("task_id") or "",
        ),
        reverse=True,
    )

    diagnostics = {
        "raw_filtered_task_occurrences": raw_occurrences,
        "resolved_task_occurrences": resolved_occurrences,
        "unique_primary_filter_candidates": len(task_store),
        "unique_matching_tasks": len(records),
        "duplicate_occurrences_removed": max(
            resolved_occurrences - len(task_store),
            0,
        ),
        "subtask_occurrences_excluded": subtasks_excluded,
        "occurrences_without_task_id": occurrences_without_task_id,
        "unresolved_issue_type_occurrences_excluded": (
            unresolved_issue_type_occurrences
        ),
        "conflicting_issue_type_occurrences": conflicting_type_occurrences,
        "resolved_occurrences_by_type_before_deduplication": {
            "production": resolved_occurrences_by_type["production"],
            "uat": resolved_occurrences_by_type["uat"],
        },
        "api_filter_modes_by_list": dict(sorted(filter_modes.items())),
        "component_validation": {
            "required": require_component,
            "field_name": COMPONENT_FIELD_NAME,
            "expected_value": CRD_COMPONENT_VALUE,
            "match_count": component_counts["match"],
            "mismatch_count": component_counts["mismatch"],
            "missing_count": component_counts["missing"],
            "strict_exclusions": component_strict_exclusions,
            "comparison": "casefolded_alphanumeric",
            "equivalent_examples": [
                "Customer - Reported Defects",
                "Customer-Reported Defects",
            ],
        },
    }
    return records, diagnostics


def percentage(numerator: int, denominator: int) -> float:
    if not denominator:
        return 0.0
    return round(numerator / denominator * 100.0, 2)


def action_metric(
    records: list[dict[str, Any]],
    action_name: str,
) -> dict[str, Any]:
    total = len(records)
    present = sum(1 for item in records if item[action_name]["present"])
    return {
        "present": present,
        "missing": total - present,
        "total": total,
        "completion_percent": percentage(present, total),
    }


def metric_for(records: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(records)
    all_present = sum(1 for item in records if item["all_actions_present"])
    status_counts = Counter(str(item.get("status") or "Unknown") for item in records)
    return {
        "count": total,
        "rca": action_metric(records, "rca"),
        "ca": action_metric(records, "ca"),
        "pa": action_metric(records, "pa"),
        "all_rca_ca_pa_present": {
            "count": all_present,
            "missing_any": total - all_present,
            "total": total,
            "completion_percent": percentage(all_present, total),
        },
        "status_counts": dict(
            sorted(status_counts.items(), key=lambda item: normalize(item[0]))
        ),
    }


def metrics_by_environment(records: list[dict[str, Any]]) -> dict[str, Any]:
    production = [item for item in records if item["environment"] == "production"]
    uat = [item for item in records if item["environment"] == "uat"]
    return {
        "production": metric_for(production),
        "uat": metric_for(uat),
        "combined": metric_for(records),
    }


def date_range_for(records: list[dict[str, Any]]) -> dict[str, str | None]:
    values = sorted(
        item["date_created_utc"]
        for item in records
        if item.get("date_created_utc")
    )
    return {
        "earliest_created_at_utc": values[0] if values else None,
        "latest_created_at_utc": values[-1] if values else None,
    }


def build_status_catalog(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    catalog: dict[tuple[str, str | None, str | None], dict[str, Any]] = {}
    for item in records:
        status = item.get("status_meta", {})
        if not isinstance(status, dict):
            continue
        name = str(status.get("name") or "Unknown")
        key = (normalize(name), status.get("category"), status.get("color"))
        catalog[key] = {
            "name": name,
            "category": status.get("category"),
            "raw_type": status.get("raw_type"),
            "color": status.get("color"),
        }
    return sorted(catalog.values(), key=lambda item: normalize(item["name"]))


def build_report(
    *,
    space_name: str,
    lists: list[ListLocation],
    records: list[dict[str, Any]],
    diagnostics: dict[str, Any],
    include_subtasks: bool,
    require_component: bool,
    client_request_count: int,
    started_at: datetime,
    completed_at: datetime,
) -> dict[str, Any]:
    top_level_records = [item for item in records if not item["is_subtask"]]
    subtask_records = [item for item in records if item["is_subtask"]]

    default_metrics = metrics_by_environment(top_level_records)
    including_subtasks_metrics = metrics_by_environment(records)

    production_all = [
        item for item in records if item["environment"] == "production"
    ]
    uat_all = [item for item in records if item["environment"] == "uat"]

    sync = {
        "status": "success",
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "duration_seconds": round((completed_at - started_at).total_seconds(), 3),
        "api_get_requests": client_request_count,
        "lists_scanned": len(lists),
        "task_occurrences_scanned": diagnostics["raw_filtered_task_occurrences"],
        "unique_tasks": len(records),
        "duplicate_occurrences_removed": diagnostics[
            "duplicate_occurrences_removed"
        ],
        "subtasks_excluded_during_extraction": diagnostics[
            "subtask_occurrences_excluded"
        ],
        "production_records_found": len(production_all),
        "uat_records_found": len(uat_all),
    }

    filter_definition = {
        "primary": {
            "field_id": ISSUE_TYPE_FIELD_ID,
            "field_name": ISSUE_TYPE_FIELD_NAME,
            "operator": "=",
            "options": {
                "production": {
                    "option_id": PROD_OPTION_ID,
                    "name": PROD_OPTION_NAME,
                },
                "uat": {
                    "option_id": UAT_OPTION_ID,
                    "name": UAT_OPTION_NAME,
                },
            },
        },
        "secondary_component": {
            "field_id": COMPONENT_FIELD_ID or None,
            "field_name": COMPONENT_FIELD_NAME,
            "expected_value": CRD_COMPONENT_VALUE,
            "mode": "required" if require_component else "diagnostic_only",
            "comparison": "casefolded_alphanumeric",
        },
    }

    return {
        "schema_version": SCHEMA_VERSION,
        "source": {
            "system": "clickup",
            "api_version": "v2",
            "space_id": CLICKUP_SPACE_ID,
            "space_name": space_name,
        },
        "generated_at": completed_at.isoformat(),
        "sync": sync,
        "filter_definition": filter_definition,
        "output_fields": {
            "issue_type": {
                "field_id": ISSUE_TYPE_FIELD_ID,
                "field_name": ISSUE_TYPE_FIELD_NAME,
            },
            "component": {
                "field_id": COMPONENT_FIELD_ID or None,
                "field_name": COMPONENT_FIELD_NAME,
            },
            "rca": {"field_id": RCA_FIELD_ID, "field_name": RCA_FIELD_NAME},
            "ca": {"field_id": CA_FIELD_ID, "field_name": CA_FIELD_NAME},
            "pa": {"field_id": PA_FIELD_ID, "field_name": PA_FIELD_NAME},
        },
        "reporting_policy": {
            "metric_date_basis": "date_created_utc",
            "week_starts_on": "monday",
            "week_end_is_exclusive": True,
            "timezone": REPORTING_TIMEZONE,
            "frontend_filters_use_database_or_snapshot": True,
            "changing_filters_triggers_clickup_sync": False,
            "default_kpis_exclude_subtasks": True,
            "missing_definition": "null_empty_or_whitespace",
        },
        "scope": {
            "include_closed": True,
            "include_subtasks_in_storage": include_subtasks,
            "deduplicate_by": "task_id",
            "include_tasks_in_multiple_lists": True,
            "archived_lists": False,
            "component_required": require_component,
        },
        "summary": {
            "total_records": len(records),
            "top_level_web_issues": len(top_level_records),
            "subtasks": len(subtask_records),
            "production_records_including_subtasks": len(production_all),
            "uat_records_including_subtasks": len(uat_all),
            "production_issues": default_metrics["production"]["count"],
            "uat_issues": default_metrics["uat"]["count"],
        },
        # Dashboard metrics exclude subtasks by default.
        "metrics": default_metrics,
        "metrics_including_subtasks": including_subtasks_metrics,
        "catalogs": {
            "environments": [
                {
                    "key": "production",
                    "name": "Production",
                    "clickup_option_name": PROD_OPTION_NAME,
                },
                {
                    "key": "uat",
                    "name": "UAT",
                    "clickup_option_name": UAT_OPTION_NAME,
                },
            ],
            "statuses": build_status_catalog(records),
            "locations": [item.as_dict() for item in lists],
            "created_at_range": date_range_for(records),
        },
        "diagnostics": {
            **diagnostics,
            "api_get_requests": client_request_count,
        },
        "issues": records,
        # Compatibility aliases retained for existing local frontend code.
        "space": {"id": CLICKUP_SPACE_ID, "name": space_name},
        "web_issue_filter": filter_definition["primary"],
        "component_filter": filter_definition["secondary_component"],
        "lists_scanned": len(lists),
        "total_web_issues": len(records),
    }


def validate_report(report: dict[str, Any]) -> None:
    if report.get("schema_version") != SCHEMA_VERSION:
        raise RuntimeError("Generated report has an invalid schema version.")

    issues = report.get("issues")
    if not isinstance(issues, list):
        raise RuntimeError("Generated report is missing its issues array.")

    task_ids: list[str] = []
    for issue in issues:
        if not isinstance(issue, dict):
            raise RuntimeError("Generated report contains a non-object issue.")
        task_id = str(issue.get("task_id") or "").strip()
        if not task_id:
            raise RuntimeError("Generated report contains an issue without task_id.")
        task_ids.append(task_id)
        if issue.get("environment") not in ISSUE_TYPES:
            raise RuntimeError(
                f"Issue {task_id} has an invalid environment classification."
            )
        for action in ("rca", "ca", "pa"):
            field = issue.get(action)
            if not isinstance(field, dict) or "present" not in field:
                raise RuntimeError(
                    f"Issue {task_id} has an invalid {action.upper()} object."
                )

    if len(task_ids) != len(set(task_ids)):
        raise RuntimeError("Generated report contains duplicate ClickUp task IDs.")
    if report.get("total_web_issues") != len(issues):
        raise RuntimeError("Generated report total does not match its issues array.")

    require_component = bool(report.get("scope", {}).get("component_required"))
    if require_component and any(
        issue.get("component_matches_crd") is not True for issue in issues
    ):
        raise RuntimeError(
            "A component mismatch was included while strict component mode is enabled."
        )


def write_json_atomic(output_path: Path, report: dict[str, Any]) -> None:
    output_path = output_path.expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_name(
        f".{output_path.name}.{os.getpid()}.tmp"
    )
    try:
        validate_report(report)
        with temporary_path.open("w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False, default=str)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())

        with temporary_path.open("r", encoding="utf-8") as handle:
            parsed = json.load(handle)
        validate_report(parsed)
        os.replace(temporary_path, output_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def mark(present: bool) -> str:
    return "\u2713" if present else "\u2717"


def log_metric_line(label: str, metric: dict[str, Any]) -> None:
    LOGGER.info(
        "%s Count=%s RCA=%s/%s CA=%s/%s PA=%s/%s All3=%s/%s",
        label,
        metric["count"],
        metric["rca"]["present"],
        metric["count"],
        metric["ca"]["present"],
        metric["count"],
        metric["pa"]["present"],
        metric["count"],
        metric["all_rca_ca_pa_present"]["count"],
        metric["count"],
    )


def print_report_details(report: dict[str, Any], *, quiet_details: bool) -> None:
    LOGGER.info(
        "Top-level dashboard issues: production=%s uat=%s; stored subtasks=%s",
        report["summary"]["production_issues"],
        report["summary"]["uat_issues"],
        report["summary"]["subtasks"],
    )
    log_metric_line("Production", report["metrics"]["production"])
    log_metric_line("UAT", report["metrics"]["uat"])
    log_metric_line("Combined", report["metrics"]["combined"])

    component = report["diagnostics"]["component_validation"]
    LOGGER.info(
        "Component diagnostic: mode=%s match=%s mismatch=%s missing=%s "
        "strict_exclusions=%s",
        "required" if component["required"] else "diagnostic-only",
        component["match_count"],
        component["mismatch_count"],
        component["missing_count"],
        component["strict_exclusions"],
    )

    if quiet_details:
        return

    for index, issue in enumerate(report["issues"], start=1):
        issue_label = "PROD" if issue["environment"] == "production" else "UAT"
        custom_id = issue.get("custom_id") or issue.get("task_id")
        location = issue.get("location", {})
        folder_name = location.get("folder_name") or "Space root"
        list_name = location.get("list_name") or "Unknown List"
        LOGGER.info(
            "%s. [%s] %s - %s | %s / %s | %s | RCA %s CA %s PA %s",
            index,
            issue_label,
            custom_id,
            issue["title"],
            folder_name,
            list_name,
            issue.get("status") or "Unknown",
            mark(issue["rca"]["present"]),
            mark(issue["ca"]["present"]),
            mark(issue["pa"]["present"]),
        )


def postgres_dsn() -> str:
    explicit_dsn = getattr(secrets, "POSTGRES_DSN", None)
    if explicit_dsn:
        return str(explicit_dsn)

    required = [
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]
    missing = [name for name in required if not hasattr(secrets, name)]
    if missing:
        raise RuntimeError(
            "PostgreSQL is enabled but secrets_local.py is missing: "
            + ", ".join(missing)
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
            "INSERT INTO sync_runs (started_at, status) "
            "VALUES (%s, 'running') RETURNING id",
            (started_at,),
        )
        row = cursor.fetchone()
        if row is None:
            raise RuntimeError("Could not create a PostgreSQL sync_runs row.")
        return int(row["id"])


def component_for_database(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)


def upsert_issue(cursor: Any, record: dict[str, Any], now: datetime) -> str:
    cursor.execute(
        "SELECT record_hash FROM issues WHERE task_id = %s",
        (record["task_id"],),
    )
    existing = cursor.fetchone()
    change_type = (
        "inserted"
        if existing is None
        else (
            "unchanged"
            if existing["record_hash"] == record["record_hash"]
            else "updated"
        )
    )

    cursor.execute(
        """
        INSERT INTO issues (
            task_id, custom_id, title, clickup_url, source_space_id,
            issue_type_field_id, issue_type_option_id, issue_type_name,
            component, component_matches_crd, environment,
            raw_status, status_category, status_color, created_at, updated_at,
            closed_at, parent_task_id, is_subtask, is_reportable,
            home_list_id, home_list_name, rca_text, ca_text, pa_text,
            rca_present, ca_present, pa_present, first_seen_at, last_seen_at,
            source_updated_at, record_hash
        ) VALUES (
            %(task_id)s, %(custom_id)s, %(title)s, %(url)s, %(space_id)s,
            %(issue_type_field_id)s, %(issue_type_option_id)s,
            %(issue_type_name)s, %(component)s, %(component_matches_crd)s,
            %(environment)s, %(status)s, %(status_category)s,
            %(status_color)s, %(created_at)s, %(updated_at)s, %(closed_at)s,
            %(parent_task_id)s, %(is_subtask)s, TRUE, %(home_list_id)s,
            %(home_list_name)s, %(rca_text)s, %(ca_text)s, %(pa_text)s,
            %(rca_present)s, %(ca_present)s, %(pa_present)s, %(now)s,
            %(now)s, %(updated_at)s, %(record_hash)s
        )
        ON CONFLICT (task_id) DO UPDATE SET
            custom_id = EXCLUDED.custom_id,
            title = EXCLUDED.title,
            clickup_url = EXCLUDED.clickup_url,
            source_space_id = EXCLUDED.source_space_id,
            issue_type_field_id = EXCLUDED.issue_type_field_id,
            issue_type_option_id = EXCLUDED.issue_type_option_id,
            issue_type_name = EXCLUDED.issue_type_name,
            component = EXCLUDED.component,
            component_matches_crd = EXCLUDED.component_matches_crd,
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
            record_hash = EXCLUDED.record_hash
        """,
        {
            "task_id": record["task_id"],
            "custom_id": record["custom_id"],
            "title": record["title"],
            "url": record["url"],
            "space_id": CLICKUP_SPACE_ID,
            "issue_type_field_id": record["issue_type"]["field_id"],
            "issue_type_option_id": record["issue_type"]["option_id"],
            "issue_type_name": record["issue_type"]["name"],
            "component": component_for_database(record.get("component")),
            "component_matches_crd": record.get("component_matches_crd"),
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
    cursor.execute(
        "DELETE FROM issue_locations WHERE task_id = %s",
        (record["task_id"],),
    )
    home_list_id = record["home_list"]["id"]
    for location in record["seen_in_lists"]:
        cursor.execute(
            """
            INSERT INTO issue_locations (
                task_id, list_id, list_name, folder_id, folder_name,
                is_home_location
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
            record["task_id"],
            sync_run_id,
            captured_at,
            record["status"],
            record["environment"],
            record["rca"]["present"],
            record["ca"]["present"],
            record["pa"]["present"],
            record["rca"]["value"],
            record["ca"]["value"],
            record["pa"]["value"],
            record["record_hash"],
        ),
    )


def write_to_postgres(
    records: list[dict[str, Any]],
    report: dict[str, Any],
    started_at: datetime,
) -> dict[str, int]:
    counts = {
        "inserted": 0,
        "updated": 0,
        "unchanged": 0,
        "deactivated": 0,
    }
    now = utc_now()

    with database_connection() as connection:
        # Schema and run creation are committed separately so a failed data
        # transaction can still be recorded as a failed sync run.
        initialize_schema(connection)
        connection.commit()

        sync_run_id = start_sync_run(connection, started_at)
        connection.commit()

        try:
            with connection.cursor() as cursor:
                # Existing rows created by pre-3.2 versions belong to this
                # dedicated local dashboard database unless already tagged.
                cursor.execute(
                    """
                    UPDATE issues
                    SET source_space_id = %s
                    WHERE source_space_id IS NULL
                    """,
                    (CLICKUP_SPACE_ID,),
                )

                for record in records:
                    change_type = upsert_issue(cursor, record, now)
                    counts[change_type] += 1
                    replace_locations(cursor, record)
                    insert_snapshot_if_changed(
                        cursor,
                        record,
                        sync_run_id,
                        now,
                    )

                # Preserve history but stop old or reclassified issues from
                # appearing in current API queries.
                cursor.execute(
                    """
                    UPDATE issues
                    SET is_reportable = FALSE
                    WHERE source_space_id = %s
                      AND is_reportable = TRUE
                      AND last_seen_at < %s
                    """,
                    (CLICKUP_SPACE_ID, now),
                )
                counts["deactivated"] = int(cursor.rowcount or 0)

                component = report["diagnostics"]["component_validation"]
                cursor.execute(
                    """
                    UPDATE sync_runs
                    SET completed_at = %s,
                        status = 'success',
                        lists_scanned = %s,
                        task_occurrences_scanned = %s,
                        unique_tasks_scanned = %s,
                        issues_found = %s,
                        inserted_count = %s,
                        updated_count = %s,
                        unchanged_count = %s,
                        api_get_requests = %s,
                        production_issues_found = %s,
                        uat_issues_found = %s,
                        deactivated_count = %s,
                        component_match_count = %s,
                        component_mismatch_count = %s,
                        component_missing_count = %s
                    WHERE id = %s
                    """,
                    (
                        now,
                        report["sync"]["lists_scanned"],
                        report["sync"]["task_occurrences_scanned"],
                        report["sync"]["unique_tasks"],
                        len(records),
                        counts["inserted"],
                        counts["updated"],
                        counts["unchanged"],
                        report["sync"]["api_get_requests"],
                        report["summary"]["production_issues"],
                        report["summary"]["uat_issues"],
                        counts["deactivated"],
                        component["match_count"],
                        component["mismatch_count"],
                        component["missing_count"],
                        sync_run_id,
                    ),
                )
            connection.commit()
        except Exception as error:
            connection.rollback()
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE sync_runs
                    SET completed_at = %s,
                        status = 'failed',
                        error_message = %s
                    WHERE id = %s
                    """,
                    (utc_now(), str(error), sync_run_id),
                )
            connection.commit()
            raise
    return counts


def main() -> int:
    args = parse_args()
    output_path = Path(args.output) if args.output else OUTPUT_FILE
    include_subtasks = (
        INCLUDE_SUBTASKS_DEFAULT
        if args.include_subtasks is None
        else bool(args.include_subtasks)
    )
    require_component = (
        REQUIRE_CRD_COMPONENT_DEFAULT
        if args.require_component is None
        else bool(args.require_component)
    )
    allow_empty = bool(args.allow_empty or ALLOW_EMPTY_SYNC_DEFAULT)
    write_json = bool(WRITE_JSON_SNAPSHOT_DEFAULT and not args.no_json)
    write_postgres = bool(WRITE_TO_POSTGRES_DEFAULT and not args.no_postgres)

    started_at = utc_now()
    timer = perf_counter()

    try:
        with OutputFileLock(output_path):
            client = ClickUpClient(CLICKUP_TOKEN)
            LOGGER.info("Reading ClickUp Space %s", CLICKUP_SPACE_ID)
            space = client.get_json(f"/space/{CLICKUP_SPACE_ID}")
            space_name = str(
                space.get("name") or CLICKUP_SPACE_NAME or f"Space {CLICKUP_SPACE_ID}"
            )

            LOGGER.info("Discovering all active Lists in %s", space_name)
            lists = discover_lists(client, CLICKUP_SPACE_ID)
            if not lists:
                raise RuntimeError(
                    "No active Lists were discovered in the configured Space."
                )
            LOGGER.info("Found %s Lists", len(lists))
            LOGGER.info(
                "Primary filter: %s = %s OR %s",
                ISSUE_TYPE_FIELD_NAME,
                PROD_OPTION_NAME,
                UAT_OPTION_NAME,
            )
            LOGGER.info(
                "Component check: %s (%s)",
                CRD_COMPONENT_VALUE,
                "required" if require_component else "diagnostic-only",
            )

            records, diagnostics = collect_issues(
                client,
                lists,
                include_subtasks=include_subtasks,
                filter_mode=str(args.filter_mode),
                require_component=require_component,
                debug=bool(args.debug),
            )

            # Some ClickUp workspaces accept the combined option-array filter
            # but return no rows instead of rejecting it. In auto mode, retry
            # the reliable one-option-at-a-time strategy before treating the
            # result as genuinely empty.
            if not records and str(args.filter_mode) == "auto":
                LOGGER.warning(
                    "Combined auto filter returned zero issues; retrying all "
                    "Lists with separate Production and UAT filters"
                )
                records, diagnostics = collect_issues(
                    client,
                    lists,
                    include_subtasks=include_subtasks,
                    filter_mode="split",
                    require_component=require_component,
                    debug=bool(args.debug),
                )
                diagnostics["auto_zero_result_split_retry"] = True
            else:
                diagnostics["auto_zero_result_split_retry"] = False

            LOGGER.info(
                "Fetched %s filtered task occurrences; retained %s unique issues",
                diagnostics["raw_filtered_task_occurrences"],
                len(records),
            )

            if not records and not allow_empty:
                component = diagnostics["component_validation"]
                raise RuntimeError(
                    "The synchronization produced zero issues. No JSON or database "
                    "state was replaced. Verify the Issue Type - Web field/option IDs "
                    "or run with --filter-mode split. Component diagnostics: "
                    f"match={component['match_count']} "
                    f"mismatch={component['mismatch_count']} "
                    f"missing={component['missing_count']}. Use --allow-empty only "
                    "when a zero-issue workspace is expected."
                )

            completed_at = utc_now()
            report = build_report(
                space_name=space_name,
                lists=lists,
                records=records,
                diagnostics=diagnostics,
                include_subtasks=include_subtasks,
                require_component=require_component,
                client_request_count=client.request_count,
                started_at=started_at,
                completed_at=completed_at,
            )
            validate_report(report)
            print_report_details(report, quiet_details=bool(args.quiet_details))

            if write_json:
                write_json_atomic(output_path, report)
                LOGGER.info(
                    "JSON snapshot written atomically to %s",
                    output_path.expanduser().resolve(),
                )
            else:
                LOGGER.info("JSON writing disabled for this run")

            if write_postgres:
                counts = write_to_postgres(records, report, started_at)
                LOGGER.info(
                    "PostgreSQL sync complete: inserted=%s updated=%s "
                    "unchanged=%s deactivated=%s",
                    counts["inserted"],
                    counts["updated"],
                    counts["unchanged"],
                    counts["deactivated"],
                )
            else:
                LOGGER.warning(
                    "PostgreSQL writing is disabled. Set "
                    "CRD_WRITE_TO_POSTGRES = True in secrets_local.py when ready."
                )

            LOGGER.info("Sync finished in %.2f seconds", perf_counter() - timer)
            return 0

    except (ClickUpAPIError, RuntimeError, OSError, json.JSONDecodeError) as error:
        LOGGER.exception("CRD synchronization failed: %s", error)
        return 1
    except KeyboardInterrupt:
        LOGGER.warning("Synchronization cancelled")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
