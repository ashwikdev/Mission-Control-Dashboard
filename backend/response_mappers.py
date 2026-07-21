from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any


def iso_or_none(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def json_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return []
    return []


def format_period_label(from_date: date | None, to_date: date | None) -> str:
    if from_date and to_date:
        inclusive_end = to_date - timedelta(days=1)
        if (
            from_date.year == inclusive_end.year
            and from_date.month == inclusive_end.month
        ):
            return (
                f"{from_date.strftime('%b')} {from_date.day} - "
                f"{inclusive_end.day}, {inclusive_end.year}"
            )
        return (
            f"{from_date.strftime('%b')} {from_date.day}, {from_date.year} - "
            f"{inclusive_end.strftime('%b')} {inclusive_end.day}, {inclusive_end.year}"
        )
    if from_date:
        return f"From {from_date.isoformat()}"
    if to_date:
        return f"Before {to_date.isoformat()}"
    return "All time"


def empty_metrics() -> dict[str, Any]:
    return {
        "count": 0,
        "rca": {
            "present": 0,
            "missing": 0,
            "total": 0,
            "completion_percent": 0.0,
        },
        "ca": {
            "present": 0,
            "missing": 0,
            "total": 0,
            "completion_percent": 0.0,
        },
        "pa": {
            "present": 0,
            "missing": 0,
            "total": 0,
            "completion_percent": 0.0,
        },
        "all_three_present": 0,
    }


def percentage(present: int, total: int) -> float:
    return round((present / total * 100.0), 2) if total else 0.0


def metrics_from_row(row: dict[str, Any]) -> dict[str, Any]:
    total = int(row.get("total") or 0)
    rca = int(row.get("rca_present") or 0)
    ca = int(row.get("ca_present") or 0)
    pa = int(row.get("pa_present") or 0)
    return {
        "count": total,
        "rca": {
            "present": rca,
            "missing": total - rca,
            "total": total,
            "completion_percent": percentage(rca, total),
        },
        "ca": {
            "present": ca,
            "missing": total - ca,
            "total": total,
            "completion_percent": percentage(ca, total),
        },
        "pa": {
            "present": pa,
            "missing": total - pa,
            "total": total,
            "completion_percent": percentage(pa, total),
        },
        "all_three_present": int(row.get("all_three_present") or 0),
    }


def project_summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "project_id": str(row["project_id"]),
        "clickup_id": row["clickup_id"],
        "name": row["name"],
        "scope_type": row["scope_type"],
        "status": row["status"],
        "last_successful_sync_at": iso_or_none(row.get("last_successful_sync_at")),
        "last_sync_status": row.get("last_sync_status"),
        "warnings": json_list(row.get("warnings")),
    }


def location_object(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "folder_id": row.get("folder_id"),
        "folder_name": row.get("folder_name"),
        "list_id": row.get("list_id"),
        "list_name": row.get("list_name") or "Unknown List",
    }
