#!/usr/bin/env python3
"""Audit ClickUp Custom Field consistency across every active List in a Workspace.

The audit focuses on the CRD dashboard mappings:

* RCA
* CA
* PA
* Issue Type - Web
  * External Bug - Prod
  * External Bug - UAT

For every active List in every accessible Space, the script:

1. discovers the Workspace hierarchy;
2. retrieves List-accessible Custom Fields;
3. checks field IDs, field types, and task-type applicability;
4. checks the Production/UAT dropdown option IDs;
5. reports complete, partial, missing, duplicate, and inconsistent mappings;
6. writes detailed CSV files for troubleshooting.

Configuration is loaded from ``secrets.local`` by default:

    CLICKUP_API_TOKEN=pk_xxxxxxxxxxxx
    TEAM_ID=43231889

Typical commands:

    python field_audit.py
    python field_audit.py --secrets-file /path/to/secrets.local
    python field_audit.py --output-dir audit_output
    python field_audit.py --include-archived
    python field_audit.py --no-throttle

Exit codes:

    0  Audit completed and all required mappings are consistent.
    1  Fatal configuration or API failure.
    2  Audit completed, but inconsistencies or missing mappings were found.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import requests

try:
    from dotenv import dotenv_values
except ImportError:  # pragma: no cover - handled at runtime
    dotenv_values = None

try:
    from tabulate import tabulate
except ImportError:  # pragma: no cover - optional dependency
    tabulate = None


BASE_URL = "https://api.clickup.com/api/v2"
DEFAULT_TIMEOUT_SECONDS = 45
DEFAULT_MAX_RETRIES = 4
DEFAULT_MIN_REQUEST_INTERVAL_SECONDS = 0.7

REQUIRED_LOGICAL_FIELDS = {
    "rca": {
        "display_name": "RCA",
        "accepted_names": ("RCA", "Root Cause Analysis", "Root Cause"),
        "expected_types": {
            "text",
            "short_text",
            "long_text",
            "textarea",
            "rich_text",
        },
    },
    "ca": {
        "display_name": "CA",
        "accepted_names": ("CA", "Corrective Action"),
        "expected_types": {
            "text",
            "short_text",
            "long_text",
            "textarea",
            "rich_text",
        },
    },
    "pa": {
        "display_name": "PA",
        "accepted_names": ("PA", "Preventive Action"),
        "expected_types": {
            "text",
            "short_text",
            "long_text",
            "textarea",
            "rich_text",
        },
    },
    "issue_type": {
        "display_name": "Issue Type - Web",
        "accepted_names": ("Issue Type - Web", "Issue Type Web"),
        "expected_types": {"drop_down", "dropdown"},
    },
}

REQUIRED_ISSUE_OPTIONS = {
    "production": {
        "display_name": "External Bug - Prod",
        "accepted_names": (
            "External Bug - Prod",
            "External Bug Prod",
        ),
    },
    "uat": {
        "display_name": "External Bug - UAT",
        "accepted_names": (
            "External Bug - UAT",
            "External Bug UAT",
        ),
    },
}


class AuditError(RuntimeError):
    """Raised for fatal audit failures."""


@dataclass(frozen=True)
class Location:
    workspace_id: str
    space_id: str
    space_name: str
    folder_id: str | None
    folder_name: str | None
    list_id: str
    list_name: str

    @property
    def path(self) -> str:
        if self.folder_name:
            return f"{self.space_name} / {self.folder_name} / {self.list_name}"
        return f"{self.space_name} / Space root / {self.list_name}"


@dataclass
class AuditFinding:
    location: Location
    logical_field: str
    expected_name: str
    status: str
    matched_name: str | None = None
    field_id: str | None = None
    field_type: str | None = None
    match_kind: str | None = None
    applied_objects: str | None = None
    notes: str | None = None


@dataclass
class OptionFinding:
    location: Location
    parent_field_id: str | None
    parent_field_name: str | None
    logical_option: str
    expected_name: str
    status: str
    option_id: str | None = None
    matched_name: str | None = None
    match_kind: str | None = None
    notes: str | None = None


@dataclass
class AuditState:
    locations: list[Location] = field(default_factory=list)
    field_findings: list[AuditFinding] = field(default_factory=list)
    option_findings: list[OptionFinding] = field(default_factory=list)
    hierarchy_errors: list[dict[str, str]] = field(default_factory=list)
    request_count: int = 0


class ClickUpClient:
    """Retry-aware ClickUp API v2 client with conservative throttling."""

    def __init__(
        self,
        token: str,
        *,
        timeout_seconds: int,
        max_retries: int,
        min_request_interval_seconds: float,
        throttle: bool,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.min_request_interval_seconds = min_request_interval_seconds
        self.throttle = throttle
        self.request_count = 0
        self._last_request_started = 0.0
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": token,
                "Accept": "application/json",
                "User-Agent": "clickup-crd-field-audit/1.0",
            }
        )

    def get_json(
        self,
        endpoint: str,
        *,
        params: dict[str, Any] | None = None,
        allow_statuses: Iterable[int] = (),
    ) -> tuple[dict[str, Any] | None, int]:
        url = f"{BASE_URL}{endpoint}"
        allowed = set(allow_statuses)
        last_error: Exception | None = None

        for attempt in range(self.max_retries):
            self._throttle_if_needed()
            try:
                self.request_count += 1
                self._last_request_started = time.monotonic()
                response = self.session.get(
                    url,
                    params=params,
                    timeout=self.timeout_seconds,
                )
            except requests.RequestException as error:
                last_error = error
                if attempt == self.max_retries - 1:
                    raise AuditError(
                        f"Could not reach ClickUp after {self.max_retries} attempts: {error}"
                    ) from error
                time.sleep(2**attempt)
                continue

            if response.status_code in allowed:
                return None, response.status_code

            if response.status_code == 429:
                if attempt == self.max_retries - 1:
                    raise self._http_error(response)
                time.sleep(self._retry_delay(response, attempt))
                continue

            if 500 <= response.status_code < 600:
                if attempt == self.max_retries - 1:
                    raise self._http_error(response)
                time.sleep(2**attempt)
                continue

            if not response.ok:
                raise self._http_error(response)

            try:
                payload = response.json()
            except ValueError as error:
                raise AuditError(
                    f"ClickUp returned non-JSON content for {response.url}: "
                    f"{response.text[:1000]}"
                ) from error

            if not isinstance(payload, dict):
                raise AuditError(
                    f"ClickUp returned an unexpected JSON value for {response.url}."
                )

            self._respect_rate_limit_headers(response)
            return payload, response.status_code

        raise AuditError(f"ClickUp request failed: {last_error}")

    def _throttle_if_needed(self) -> None:
        if not self.throttle or self._last_request_started <= 0:
            return
        elapsed = time.monotonic() - self._last_request_started
        remaining = self.min_request_interval_seconds - elapsed
        if remaining > 0:
            time.sleep(remaining)

    def _respect_rate_limit_headers(self, response: requests.Response) -> None:
        if not self.throttle:
            return
        remaining = response.headers.get("X-RateLimit-Remaining")
        reset = response.headers.get("X-RateLimit-Reset")
        try:
            if remaining is not None and int(remaining) <= 1 and reset is not None:
                reset_epoch = float(reset)
                delay = max(reset_epoch - time.time(), 0.0)
                if delay > 0:
                    time.sleep(delay + 0.25)
        except (TypeError, ValueError):
            return

    @staticmethod
    def _retry_delay(response: requests.Response, attempt: int) -> float:
        retry_after = response.headers.get("Retry-After")
        try:
            if retry_after:
                return max(float(retry_after), 1.0)
        except ValueError:
            pass

        reset = response.headers.get("X-RateLimit-Reset")
        try:
            if reset:
                return max(float(reset) - time.time(), 1.0)
        except ValueError:
            pass

        return float(2**attempt)

    @staticmethod
    def _http_error(response: requests.Response) -> AuditError:
        return AuditError(
            "ClickUp request failed.\n"
            f"Status: {response.status_code}\n"
            f"URL: {response.url}\n"
            f"Response: {response.text[:4000]}"
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit ClickUp CRD Custom Field IDs across all active Lists."
    )
    parser.add_argument(
        "--secrets-file",
        default="secrets.local",
        help="Path to dotenv-style secrets file (default: secrets.local).",
    )
    parser.add_argument(
        "--output-dir",
        default="field_audit_output",
        help="Directory for CSV and JSON output files.",
    )
    parser.add_argument(
        "--include-archived",
        action="store_true",
        help="Include archived Spaces, Folders, and Lists where the API supports it.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"HTTP timeout in seconds (default: {DEFAULT_TIMEOUT_SECONDS}).",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=DEFAULT_MAX_RETRIES,
        help=f"Maximum request attempts (default: {DEFAULT_MAX_RETRIES}).",
    )
    parser.add_argument(
        "--request-interval",
        type=float,
        default=DEFAULT_MIN_REQUEST_INTERVAL_SECONDS,
        help=(
            "Minimum seconds between requests when throttling is enabled "
            f"(default: {DEFAULT_MIN_REQUEST_INTERVAL_SECONDS})."
        ),
    )
    parser.add_argument(
        "--no-throttle",
        action="store_true",
        help="Disable the conservative fixed request interval.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging.",
    )
    return parser.parse_args()


def configure_logging(verbose: bool) -> logging.Logger:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    return logging.getLogger("field_audit")


def load_configuration(path: Path) -> tuple[str, str]:
    values: dict[str, Any] = {}

    if dotenv_values is not None:
        if path.exists():
            values.update(dotenv_values(path))
    else:
        if path.exists():
            for raw_line in path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")

    token = str(
        values.get("CLICKUP_API_TOKEN")
        or values.get("CLICKUP_TOKEN")
        or os.getenv("CLICKUP_API_TOKEN")
        or os.getenv("CLICKUP_TOKEN")
        or ""
    ).strip()
    team_id = str(
        values.get("TEAM_ID")
        or values.get("CLICKUP_TEAM_ID")
        or values.get("WORKSPACE_ID")
        or os.getenv("TEAM_ID")
        or os.getenv("CLICKUP_TEAM_ID")
        or os.getenv("WORKSPACE_ID")
        or ""
    ).strip()

    if not token:
        raise AuditError(
            f"Missing CLICKUP_API_TOKEN in {path} or environment variables."
        )
    if not team_id:
        raise AuditError(f"Missing TEAM_ID in {path} or environment variables.")
    return token, team_id


def normalize_name(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def loose_normalize_name(value: Any) -> str:
    return "".join(character for character in normalize_name(value) if character.isalnum())


def find_name_match(
    actual_name: Any,
    accepted_names: Iterable[str],
) -> str | None:
    actual_exact = normalize_name(actual_name)
    exact_names = {normalize_name(name) for name in accepted_names}
    if actual_exact in exact_names:
        return "exact"

    actual_loose = loose_normalize_name(actual_name)
    loose_names = {loose_normalize_name(name) for name in accepted_names}
    if actual_loose in loose_names:
        return "loose"
    return None


def expect_list(payload: dict[str, Any], key: str, context: str) -> list[Any]:
    value = payload.get(key, [])
    if not isinstance(value, list):
        raise AuditError(f"Expected '{key}' to be a list for {context}.")
    return value


def discover_locations(
    client: ClickUpClient,
    team_id: str,
    *,
    include_archived: bool,
    logger: logging.Logger,
    state: AuditState,
) -> list[Location]:
    archived = "true" if include_archived else "false"
    spaces_payload, _ = client.get_json(
        f"/team/{team_id}/space",
        params={"archived": archived},
    )
    if spaces_payload is None:
        raise AuditError("Workspace Spaces response was empty.")

    spaces = expect_list(spaces_payload, "spaces", "Workspace Spaces")
    unique_locations: dict[str, Location] = {}

    for space_index, space in enumerate(spaces, start=1):
        if not isinstance(space, dict):
            continue
        space_id = str(space.get("id") or "").strip()
        if not space_id:
            continue
        space_name = str(space.get("name") or f"Space {space_id}")
        logger.info("[%s/%s] Discovering %s", space_index, len(spaces), space_name)

        root_payload, root_status = client.get_json(
            f"/space/{space_id}/list",
            params={"archived": archived},
            allow_statuses=(401, 403, 404),
        )
        if root_payload is None:
            state.hierarchy_errors.append(
                {
                    "level": "space_root_lists",
                    "space_id": space_id,
                    "space_name": space_name,
                    "status": str(root_status),
                    "message": "Could not read folderless Lists.",
                }
            )
        else:
            for item in expect_list(root_payload, "lists", f"root Lists in {space_name}"):
                if not isinstance(item, dict):
                    continue
                list_id = str(item.get("id") or "").strip()
                if not list_id:
                    continue
                unique_locations[list_id] = Location(
                    workspace_id=team_id,
                    space_id=space_id,
                    space_name=space_name,
                    folder_id=None,
                    folder_name=None,
                    list_id=list_id,
                    list_name=str(item.get("name") or f"List {list_id}"),
                )

        folders_payload, folder_status = client.get_json(
            f"/space/{space_id}/folder",
            params={"archived": archived},
            allow_statuses=(401, 403, 404),
        )
        if folders_payload is None:
            state.hierarchy_errors.append(
                {
                    "level": "space_folders",
                    "space_id": space_id,
                    "space_name": space_name,
                    "status": str(folder_status),
                    "message": "Could not read Folders.",
                }
            )
            continue

        folders = expect_list(folders_payload, "folders", f"Folders in {space_name}")
        for folder in folders:
            if not isinstance(folder, dict):
                continue
            folder_id = str(folder.get("id") or "").strip()
            if not folder_id:
                continue
            folder_name = str(folder.get("name") or f"Folder {folder_id}")

            folder_lists = folder.get("lists")
            if not isinstance(folder_lists, list) or not folder_lists:
                list_payload, list_status = client.get_json(
                    f"/folder/{folder_id}/list",
                    params={"archived": archived},
                    allow_statuses=(401, 403, 404),
                )
                if list_payload is None:
                    state.hierarchy_errors.append(
                        {
                            "level": "folder_lists",
                            "space_id": space_id,
                            "space_name": space_name,
                            "folder_id": folder_id,
                            "folder_name": folder_name,
                            "status": str(list_status),
                            "message": "Could not read Lists in Folder.",
                        }
                    )
                    continue
                folder_lists = expect_list(
                    list_payload,
                    "lists",
                    f"Lists in {space_name} / {folder_name}",
                )

            for item in folder_lists:
                if not isinstance(item, dict):
                    continue
                list_id = str(item.get("id") or "").strip()
                if not list_id:
                    continue
                unique_locations[list_id] = Location(
                    workspace_id=team_id,
                    space_id=space_id,
                    space_name=space_name,
                    folder_id=folder_id,
                    folder_name=folder_name,
                    list_id=list_id,
                    list_name=str(item.get("name") or f"List {list_id}"),
                )

    locations = sorted(
        unique_locations.values(),
        key=lambda item: (
            normalize_name(item.space_name),
            normalize_name(item.folder_name or ""),
            normalize_name(item.list_name),
            item.list_id,
        ),
    )
    return locations


def serialize_applied_objects(value: Any) -> str | None:
    if value in (None, [], {}):
        return None
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def extract_options(field_payload: dict[str, Any]) -> list[dict[str, Any]]:
    type_config = field_payload.get("type_config")
    if not isinstance(type_config, dict):
        return []
    options = type_config.get("options", [])
    return [item for item in options if isinstance(item, dict)] if isinstance(options, list) else []


def audit_location_fields(
    location: Location,
    fields: list[dict[str, Any]],
    state: AuditState,
) -> None:
    for logical_key, config in REQUIRED_LOGICAL_FIELDS.items():
        candidates: list[tuple[dict[str, Any], str]] = []
        for field_payload in fields:
            match_kind = find_name_match(
                field_payload.get("name"),
                config["accepted_names"],
            )
            if match_kind:
                candidates.append((field_payload, match_kind))

        if not candidates:
            state.field_findings.append(
                AuditFinding(
                    location=location,
                    logical_field=logical_key,
                    expected_name=config["display_name"],
                    status="NOT_FOUND",
                    notes="No matching field was returned by GET /list/{list_id}/field.",
                )
            )
            if logical_key == "issue_type":
                for option_key, option_config in REQUIRED_ISSUE_OPTIONS.items():
                    state.option_findings.append(
                        OptionFinding(
                            location=location,
                            parent_field_id=None,
                            parent_field_name=None,
                            logical_option=option_key,
                            expected_name=option_config["display_name"],
                            status="PARENT_FIELD_NOT_FOUND",
                        )
                    )
            continue

        duplicate_name = len(candidates) > 1
        for field_payload, match_kind in candidates:
            field_id = str(field_payload.get("id") or "").strip() or None
            field_name = str(field_payload.get("name") or "").strip() or None
            field_type = str(field_payload.get("type") or "").strip() or None
            type_matches = normalize_name(field_type) in {
                normalize_name(item) for item in config["expected_types"]
            }

            if duplicate_name:
                status = "DUPLICATE_NAME"
                note = f"{len(candidates)} fields matched the same logical field in this List."
            elif not type_matches:
                status = "TYPE_MISMATCH"
                note = (
                    f"Expected one of {sorted(config['expected_types'])}; "
                    f"received {field_type or 'unknown'}."
                )
            elif match_kind == "loose":
                status = "LOOSE_NAME_MATCH"
                note = "Matched only after punctuation/spacing normalization."
            else:
                status = "FOUND"
                note = None

            state.field_findings.append(
                AuditFinding(
                    location=location,
                    logical_field=logical_key,
                    expected_name=config["display_name"],
                    status=status,
                    matched_name=field_name,
                    field_id=field_id,
                    field_type=field_type,
                    match_kind=match_kind,
                    applied_objects=serialize_applied_objects(
                        field_payload.get("applied_objects")
                    ),
                    notes=note,
                )
            )

            if logical_key == "issue_type":
                audit_issue_type_options(
                    location=location,
                    field_payload=field_payload,
                    field_id=field_id,
                    field_name=field_name,
                    state=state,
                )


def audit_issue_type_options(
    *,
    location: Location,
    field_payload: dict[str, Any],
    field_id: str | None,
    field_name: str | None,
    state: AuditState,
) -> None:
    options = extract_options(field_payload)
    for logical_option, config in REQUIRED_ISSUE_OPTIONS.items():
        matches: list[tuple[dict[str, Any], str]] = []
        for option in options:
            match_kind = find_name_match(
                option.get("name") or option.get("label"),
                config["accepted_names"],
            )
            if match_kind:
                matches.append((option, match_kind))

        if not matches:
            state.option_findings.append(
                OptionFinding(
                    location=location,
                    parent_field_id=field_id,
                    parent_field_name=field_name,
                    logical_option=logical_option,
                    expected_name=config["display_name"],
                    status="NOT_FOUND",
                    notes="Expected dropdown option was not present in type_config.options.",
                )
            )
            continue

        duplicate = len(matches) > 1
        for option, match_kind in matches:
            option_id = str(option.get("id") or "").strip() or None
            option_name = str(
                option.get("name") or option.get("label") or ""
            ).strip() or None
            if duplicate:
                status = "DUPLICATE_NAME"
                notes = f"{len(matches)} options matched the same logical option."
            elif match_kind == "loose":
                status = "LOOSE_NAME_MATCH"
                notes = "Matched only after punctuation/spacing normalization."
            else:
                status = "FOUND"
                notes = None

            state.option_findings.append(
                OptionFinding(
                    location=location,
                    parent_field_id=field_id,
                    parent_field_name=field_name,
                    logical_option=logical_option,
                    expected_name=config["display_name"],
                    status=status,
                    option_id=option_id,
                    matched_name=option_name,
                    match_kind=match_kind,
                    notes=notes,
                )
            )


def run_audit(
    client: ClickUpClient,
    locations: list[Location],
    *,
    logger: logging.Logger,
    state: AuditState,
) -> None:
    for index, location in enumerate(locations, start=1):
        logger.info("[%s/%s] Auditing %s", index, len(locations), location.path)
        payload, status_code = client.get_json(
            f"/list/{location.list_id}/field",
            allow_statuses=(401, 403, 404),
        )
        if payload is None:
            state.hierarchy_errors.append(
                {
                    "level": "list_fields",
                    "space_id": location.space_id,
                    "space_name": location.space_name,
                    "folder_id": location.folder_id or "",
                    "folder_name": location.folder_name or "",
                    "list_id": location.list_id,
                    "list_name": location.list_name,
                    "status": str(status_code),
                    "message": "Could not read Custom Fields for List.",
                }
            )
            for logical_key, config in REQUIRED_LOGICAL_FIELDS.items():
                state.field_findings.append(
                    AuditFinding(
                        location=location,
                        logical_field=logical_key,
                        expected_name=config["display_name"],
                        status="ACCESS_ERROR",
                        notes=f"HTTP {status_code} while reading List Custom Fields.",
                    )
                )
            for option_key, option_config in REQUIRED_ISSUE_OPTIONS.items():
                state.option_findings.append(
                    OptionFinding(
                        location=location,
                        parent_field_id=None,
                        parent_field_name=None,
                        logical_option=option_key,
                        expected_name=option_config["display_name"],
                        status="ACCESS_ERROR",
                        notes=f"HTTP {status_code} while reading List Custom Fields.",
                    )
                )
            continue

        fields_raw = payload.get("fields", [])
        if not isinstance(fields_raw, list):
            raise AuditError(
                f"Expected fields to be a list for List {location.list_id}."
            )
        fields = [item for item in fields_raw if isinstance(item, dict)]
        audit_location_fields(location, fields, state)


def summarize_fields(state: AuditState) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    total_lists = len(state.locations)

    for logical_key, config in REQUIRED_LOGICAL_FIELDS.items():
        findings = [
            item for item in state.field_findings if item.logical_field == logical_key
        ]
        found = [item for item in findings if item.field_id]
        unique_ids = sorted({item.field_id for item in found if item.field_id})
        statuses = Counter(item.status for item in findings)
        covered_list_ids = {item.location.list_id for item in found}
        missing_count = total_lists - len(covered_list_ids)

        if statuses["ACCESS_ERROR"]:
            overall = "ACCESS_ERRORS"
        elif statuses["DUPLICATE_NAME"]:
            overall = "DUPLICATE_NAMES"
        elif len(unique_ids) > 1:
            overall = "INCONSISTENT_IDS"
        elif statuses["TYPE_MISMATCH"]:
            overall = "TYPE_MISMATCH"
        elif statuses["LOOSE_NAME_MATCH"]:
            overall = "LOOSE_MATCHES"
        elif missing_count == total_lists:
            overall = "MISSING"
        elif missing_count > 0:
            overall = "PARTIAL"
        elif len(unique_ids) == 1:
            overall = "CONSISTENT"
        else:
            overall = "UNKNOWN"

        field_types = sorted({item.field_type for item in found if item.field_type})
        rows.append(
            {
                "logical_field": logical_key,
                "expected_name": config["display_name"],
                "overall_status": overall,
                "unique_field_ids": ", ".join(unique_ids),
                "unique_id_count": len(unique_ids),
                "field_types": ", ".join(field_types),
                "lists_found": len(covered_list_ids),
                "lists_missing": missing_count,
                "total_lists": total_lists,
                "duplicate_name_rows": statuses["DUPLICATE_NAME"],
                "type_mismatch_rows": statuses["TYPE_MISMATCH"],
                "loose_match_rows": statuses["LOOSE_NAME_MATCH"],
                "access_error_rows": statuses["ACCESS_ERROR"],
            }
        )
    return rows


def summarize_options(state: AuditState) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    total_lists = len(state.locations)

    for logical_option, config in REQUIRED_ISSUE_OPTIONS.items():
        findings = [
            item
            for item in state.option_findings
            if item.logical_option == logical_option
        ]
        found = [item for item in findings if item.option_id]
        unique_ids = sorted({item.option_id for item in found if item.option_id})
        statuses = Counter(item.status for item in findings)
        covered_list_ids = {item.location.list_id for item in found}
        missing_count = total_lists - len(covered_list_ids)

        if statuses["ACCESS_ERROR"]:
            overall = "ACCESS_ERRORS"
        elif statuses["DUPLICATE_NAME"]:
            overall = "DUPLICATE_NAMES"
        elif len(unique_ids) > 1:
            overall = "INCONSISTENT_IDS"
        elif statuses["LOOSE_NAME_MATCH"]:
            overall = "LOOSE_MATCHES"
        elif missing_count == total_lists:
            overall = "MISSING"
        elif missing_count > 0:
            overall = "PARTIAL"
        elif len(unique_ids) == 1:
            overall = "CONSISTENT"
        else:
            overall = "UNKNOWN"

        rows.append(
            {
                "logical_option": logical_option,
                "expected_name": config["display_name"],
                "overall_status": overall,
                "unique_option_ids": ", ".join(unique_ids),
                "unique_id_count": len(unique_ids),
                "lists_found": len(covered_list_ids),
                "lists_missing": missing_count,
                "total_lists": total_lists,
                "duplicate_name_rows": statuses["DUPLICATE_NAME"],
                "loose_match_rows": statuses["LOOSE_NAME_MATCH"],
                "access_error_rows": statuses["ACCESS_ERROR"],
            }
        )
    return rows


def row_for_field_finding(item: AuditFinding) -> dict[str, Any]:
    location = item.location
    return {
        "workspace_id": location.workspace_id,
        "space_id": location.space_id,
        "space_name": location.space_name,
        "folder_id": location.folder_id or "",
        "folder_name": location.folder_name or "",
        "list_id": location.list_id,
        "list_name": location.list_name,
        "logical_field": item.logical_field,
        "expected_name": item.expected_name,
        "status": item.status,
        "matched_name": item.matched_name or "",
        "field_id": item.field_id or "",
        "field_type": item.field_type or "",
        "match_kind": item.match_kind or "",
        "applied_objects": item.applied_objects or "",
        "notes": item.notes or "",
    }


def row_for_option_finding(item: OptionFinding) -> dict[str, Any]:
    location = item.location
    return {
        "workspace_id": location.workspace_id,
        "space_id": location.space_id,
        "space_name": location.space_name,
        "folder_id": location.folder_id or "",
        "folder_name": location.folder_name or "",
        "list_id": location.list_id,
        "list_name": location.list_name,
        "logical_option": item.logical_option,
        "expected_name": item.expected_name,
        "status": item.status,
        "parent_field_id": item.parent_field_id or "",
        "parent_field_name": item.parent_field_name or "",
        "matched_name": item.matched_name or "",
        "option_id": item.option_id or "",
        "match_kind": item.match_kind or "",
        "notes": item.notes or "",
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_outputs(
    output_dir: Path,
    *,
    state: AuditState,
    field_summary: list[dict[str, Any]],
    option_summary: list[dict[str, Any]],
) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "field_summary": output_dir / "field_audit_summary.csv",
        "field_locations": output_dir / "field_audit_locations.csv",
        "option_summary": output_dir / "field_audit_options_summary.csv",
        "option_locations": output_dir / "field_audit_options.csv",
        "hierarchy_errors": output_dir / "field_audit_errors.csv",
        "json": output_dir / "field_audit_report.json",
    }

    write_csv(paths["field_summary"], field_summary)
    write_csv(
        paths["field_locations"],
        [row_for_field_finding(item) for item in state.field_findings],
    )
    write_csv(paths["option_summary"], option_summary)
    write_csv(
        paths["option_locations"],
        [row_for_option_finding(item) for item in state.option_findings],
    )
    write_csv(paths["hierarchy_errors"], state.hierarchy_errors)

    report = {
        "summary": {
            "lists_audited": len(state.locations),
            "api_get_requests": state.request_count,
            "hierarchy_error_count": len(state.hierarchy_errors),
        },
        "field_summary": field_summary,
        "option_summary": option_summary,
        "hierarchy_errors": state.hierarchy_errors,
        "field_locations": [
            row_for_field_finding(item) for item in state.field_findings
        ],
        "option_locations": [
            row_for_option_finding(item) for item in state.option_findings
        ],
    }
    paths["json"].write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    return paths


def print_table(headers: list[str], rows: list[list[Any]]) -> None:
    if tabulate is not None:
        print(tabulate(rows, headers=headers, tablefmt="github"))
        return

    widths = [len(header) for header in headers]
    for row in rows:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(str(value)))

    def render(row: list[Any]) -> str:
        return " | ".join(
            str(value).ljust(widths[index]) for index, value in enumerate(row)
        )

    print(render(headers))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(render(row))


def print_console_report(
    *,
    state: AuditState,
    field_summary: list[dict[str, Any]],
    option_summary: list[dict[str, Any]],
    output_paths: dict[str, Path],
) -> None:
    print()
    print("CLICKUP CRD FIELD AUDIT")
    print("=" * 80)
    print(f"Lists audited     : {len(state.locations)}")
    print(f"API GET requests  : {state.request_count}")
    print(f"Hierarchy errors  : {len(state.hierarchy_errors)}")
    print()

    print("Custom Fields")
    field_rows = [
        [
            item["expected_name"],
            item["overall_status"],
            item["unique_id_count"],
            f"{item['lists_found']}/{item['total_lists']}",
            item["field_types"] or "-",
        ]
        for item in field_summary
    ]
    print_table(
        ["Field", "Status", "Unique IDs", "List coverage", "Types"],
        field_rows,
    )
    print()

    print("Issue Type Dropdown Options")
    option_rows = [
        [
            item["expected_name"],
            item["overall_status"],
            item["unique_id_count"],
            f"{item['lists_found']}/{item['total_lists']}",
        ]
        for item in option_summary
    ]
    print_table(
        ["Option", "Status", "Unique IDs", "List coverage"],
        option_rows,
    )
    print()

    print("Output files")
    for label, path in output_paths.items():
        print(f"  {label:18}: {path.resolve()}")


def audit_has_inconsistencies(
    field_summary: list[dict[str, Any]],
    option_summary: list[dict[str, Any]],
    state: AuditState,
) -> bool:
    acceptable = {"CONSISTENT"}
    if state.hierarchy_errors:
        return True
    return any(item["overall_status"] not in acceptable for item in field_summary) or any(
        item["overall_status"] not in acceptable for item in option_summary
    )


def main() -> int:
    args = parse_args()
    logger = configure_logging(bool(args.verbose))

    try:
        secrets_path = Path(args.secrets_file).expanduser()
        token, team_id = load_configuration(secrets_path)

        client = ClickUpClient(
            token,
            timeout_seconds=max(args.timeout, 1),
            max_retries=max(args.max_retries, 1),
            min_request_interval_seconds=max(args.request_interval, 0.0),
            throttle=not bool(args.no_throttle),
        )
        state = AuditState()

        logger.info("Discovering active ClickUp hierarchy for Workspace %s", team_id)
        state.locations = discover_locations(
            client,
            team_id,
            include_archived=bool(args.include_archived),
            logger=logger,
            state=state,
        )
        if not state.locations:
            raise AuditError("No accessible Lists were discovered in the Workspace.")

        logger.info("Discovered %s unique Lists", len(state.locations))
        run_audit(client, state.locations, logger=logger, state=state)
        state.request_count = client.request_count

        field_summary = summarize_fields(state)
        option_summary = summarize_options(state)
        output_paths = write_outputs(
            Path(args.output_dir).expanduser(),
            state=state,
            field_summary=field_summary,
            option_summary=option_summary,
        )
        print_console_report(
            state=state,
            field_summary=field_summary,
            option_summary=option_summary,
            output_paths=output_paths,
        )

        if audit_has_inconsistencies(field_summary, option_summary, state):
            logger.warning("Audit completed with inconsistencies or missing coverage.")
            return 2

        logger.info("Audit completed successfully; all required mappings are consistent.")
        return 0

    except (AuditError, OSError, ValueError) as error:
        logger.error("Field audit failed: %s", error)
        return 1
    except KeyboardInterrupt:
        logger.warning("Field audit cancelled")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
