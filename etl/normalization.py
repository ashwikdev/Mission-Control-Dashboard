"""Pure value normalization and stable issue hashing."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from backend.clickup_service import FieldMapping


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_or_none(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def normalize(value: Any) -> str:
    return "" if value is None else str(value).strip().casefold()


def clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def timestamp_ms_to_utc(value: Any) -> str | None:
    if value in (None, ""):
        return None
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def find_field(task: dict[str, Any], field_id: str | None, field_name: str | None) -> dict[str, Any] | None:
    fields = task.get("custom_fields", [])
    if not isinstance(fields, list):
        return None
    if field_id:
        for field in fields:
            if isinstance(field, dict) and str(field.get("id") or "") == field_id:
                return field
    if field_name:
        for field in fields:
            if isinstance(field, dict) and normalize(field.get("name")) == normalize(field_name):
                return field
    return None


def text_field(task: dict[str, Any], mapping: FieldMapping | None) -> str | None:
    if not mapping or mapping.mapping_status != "resolved":
        return None
    field = find_field(task, mapping.clickup_field_id, mapping.clickup_field_name)
    return clean_text(field.get("value")) if field else None


def text_field_across_locations(
    task: dict[str, Any],
    list_ids: list[str],
    mappings_by_list: dict[str, dict[str, FieldMapping]],
    logical_name: str,
) -> str | None:
    for list_id in list_ids:
        value = text_field(task, mappings_by_list.get(list_id, {}).get(logical_name))
        if value:
            return value
    return None


def status_meta(task: dict[str, Any]) -> tuple[str | None, str, str | None]:
    raw = task.get("status")
    if not isinstance(raw, dict):
        return clean_text(raw), "unknown", None
    name = clean_text(raw.get("status") or raw.get("name"))
    raw_type = normalize(raw.get("type"))
    if raw_type in {"closed", "done", "complete", "completed"}:
        category = "completed"
    elif raw_type in {"open", "unstarted", "new"}:
        category = "open"
    else:
        category = raw_type or "unknown"
    return name, category, clean_text(raw.get("color"))


def parent_id(task: dict[str, Any]) -> str | None:
    value = task.get("parent")
    if isinstance(value, dict):
        value = value.get("id") or value.get("task_id")
    return clean_text(value)


def home_list(task: dict[str, Any]) -> tuple[str | None, str | None]:
    value = task.get("list")
    if not isinstance(value, dict):
        return None, None
    return clean_text(value.get("id")), clean_text(value.get("name"))


def record_hash(record: dict[str, Any]) -> str:
    relevant = {
        key: record.get(key)
        for key in (
            "title", "custom_id", "environment", "raw_status", "updated_at",
            "closed_at", "parent_task_id", "rca_text", "ca_text", "pa_text",
            "rca_present", "ca_present", "pa_present",
        )
    }
    return hashlib.sha256(
        json.dumps(relevant, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()


def ai_source_hash(record: dict[str, Any]) -> str:
    """Hash only stable fields that can change the documentation analysis."""
    relevant = {
        "title": record.get("title"),
        "description": record.get("markdown_description") or record.get("description"),
        "environment": record.get("environment"),
        "status": record.get("raw_status"),
        "priority": record.get("priority"),
        "rca": record.get("rca_text"),
        "ca": record.get("ca_text"),
        "pa": record.get("pa_text"),
    }
    return hashlib.sha256(
        json.dumps(relevant, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    ).hexdigest()
