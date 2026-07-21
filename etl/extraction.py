"""ClickUp task extraction, deduplication, and record assembly."""

from __future__ import annotations

import json
from typing import Any

from backend.clickup_service import ClickUpClient, FieldMapping, ListScope

from .config import INCLUDE_SUBTASKS, LOGGER
from .normalization import (
    ai_source_hash,
    clean_text,
    home_list,
    normalize,
    parent_id,
    record_hash,
    status_meta,
    text_field_across_locations,
    timestamp_ms_to_utc,
)


def _named_values(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    result: list[str] = []
    for value in values:
        if isinstance(value, dict):
            name = clean_text(value.get("username") or value.get("name") or value.get("email") or value.get("id"))
        else:
            name = clean_text(value)
        if name:
            result.append(name)
    return result


def _priority(task: dict[str, Any]) -> str | None:
    value = task.get("priority")
    if isinstance(value, dict):
        value = value.get("priority") or value.get("name")
    return clean_text(value)


def mapping_index(mappings: list[FieldMapping]) -> dict[str, dict[str, FieldMapping]]:
    result: dict[str, dict[str, FieldMapping]] = {}
    for mapping in mappings:
        result.setdefault(mapping.list_id, {})[mapping.logical_field_name] = mapping
    return result


def custom_filter(field_id: str, option_id: str) -> str:
    return json.dumps(
        [{"field_id": field_id, "operator": "=", "value": option_id}],
        separators=(",", ":"),
    )


def fetch_option_tasks(
    client: ClickUpClient,
    location: ListScope,
    field_id: str,
    option_id: str,
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    page = 0
    while True:
        payload = client.get_json(
            f"/list/{location.list_id}/task",
            params={
                "page": page,
                "include_closed": "true",
                "subtasks": "true" if INCLUDE_SUBTASKS else "false",
                "include_timl": "true",
                "custom_fields": custom_filter(field_id, option_id),
            },
        )
        tasks = payload.get("tasks", [])
        if not isinstance(tasks, list):
            raise RuntimeError(f"Unexpected tasks payload for List {location.list_id}")
        if not tasks:
            break
        result.extend(item for item in tasks if isinstance(item, dict))
        page += 1
    return result


def merge_task(existing: dict[str, Any] | None, incoming: dict[str, Any]) -> dict[str, Any]:
    if existing is None:
        return dict(incoming)
    existing_updated = int(existing.get("date_updated") or 0)
    incoming_updated = int(incoming.get("date_updated") or 0)
    primary, secondary = (incoming, existing) if incoming_updated >= existing_updated else (existing, incoming)
    merged = dict(primary)
    fields: dict[str, dict[str, Any]] = {}
    for source in (secondary, primary):
        for field in source.get("custom_fields", []) or []:
            if not isinstance(field, dict):
                continue
            key = str(field.get("id") or normalize(field.get("name")))
            if key:
                fields[key] = field
    if fields:
        merged["custom_fields"] = list(fields.values())
    return merged


def collect_records(
    client: ClickUpClient,
    lists: list[ListScope],
    mappings: list[FieldMapping],
) -> tuple[list[dict[str, Any]], int, list[dict[str, Any]]]:
    by_list = mapping_index(mappings)
    tasks: dict[str, dict[str, Any]] = {}
    environments: dict[str, str] = {}
    locations: dict[str, dict[str, ListScope]] = {}
    source_list_for_task: dict[str, str] = {}
    failed: list[dict[str, Any]] = []
    occurrences = 0

    for index, location in enumerate(lists, start=1):
        list_mappings = by_list.get(location.list_id, {})
        issue_mapping = list_mappings.get("issue_type")
        if not issue_mapping or issue_mapping.mapping_status != "resolved":
            LOGGER.warning("[%s/%s] Skipping unsupported List %s", index, len(lists), location.list_name)
            continue
        LOGGER.info("[%s/%s] Fetching %s", index, len(lists), location.list_name)
        try:
            env_options = (
                ("production", issue_mapping.production_option_id),
                ("uat", issue_mapping.uat_option_id),
            )
            for environment, option_id in env_options:
                if not option_id or not issue_mapping.clickup_field_id:
                    continue
                for task in fetch_option_tasks(
                    client,
                    location,
                    issue_mapping.clickup_field_id,
                    option_id,
                ):
                    occurrences += 1
                    task_id = clean_text(task.get("id"))
                    if not task_id:
                        continue
                    existing_env = environments.get(task_id)
                    if existing_env and existing_env != environment:
                        LOGGER.warning("Task %s appeared as both Prod and UAT; retaining %s", task_id, existing_env)
                    else:
                        environments.setdefault(task_id, environment)
                    tasks[task_id] = merge_task(tasks.get(task_id), task)
                    locations.setdefault(task_id, {})[location.list_id] = location
                    source_list_for_task.setdefault(task_id, location.list_id)
        except Exception as error:
            LOGGER.exception("List %s failed", location.list_name)
            failed.append(
                {
                    "list_id": location.list_id,
                    "list_name": location.list_name,
                    "error": str(error),
                }
            )

    records: list[dict[str, Any]] = []
    for task_id, task in tasks.items():
        source_list_id = source_list_for_task[task_id]
        list_mappings = by_list.get(source_list_id, {})
        seen = list(locations.get(task_id, {}).values())
        seen_list_ids = [item.list_id for item in seen]
        rca = text_field_across_locations(task, seen_list_ids, by_list, "rca")
        ca = text_field_across_locations(task, seen_list_ids, by_list, "ca")
        pa = text_field_across_locations(task, seen_list_ids, by_list, "pa")
        status_name, status_category, status_color = status_meta(task)
        parent_task_id = parent_id(task)
        home_list_id, home_list_name = home_list(task)
        issue_mapping = list_mappings["issue_type"]
        environment = environments[task_id]
        option_id = (
            issue_mapping.production_option_id
            if environment == "production"
            else issue_mapping.uat_option_id
        )
        option_name = (
            issue_mapping.production_option_name
            if environment == "production"
            else issue_mapping.uat_option_name
        )
        record = {
            "task_id": task_id,
            "custom_id": clean_text(task.get("custom_id")),
            "title": clean_text(task.get("name")) or "Untitled issue",
            "description": clean_text(task.get("description")),
            "markdown_description": clean_text(task.get("markdown_description")),
            "clickup_url": clean_text(task.get("url")),
            "environment": environment,
            "priority": _priority(task),
            "assignees": _named_values(task.get("assignees")),
            "tags": _named_values(task.get("tags")),
            "issue_type_field_id": issue_mapping.clickup_field_id,
            "issue_type_option_id": option_id,
            "issue_type_name": option_name,
            "raw_status": status_name,
            "status_category": status_category,
            "status_color": status_color,
            "created_at": timestamp_ms_to_utc(task.get("date_created")),
            "updated_at": timestamp_ms_to_utc(task.get("date_updated")),
            "closed_at": timestamp_ms_to_utc(task.get("date_closed")),
            "parent_task_id": parent_task_id,
            "is_subtask": parent_task_id is not None,
            "home_list_id": home_list_id,
            "home_list_name": home_list_name,
            "rca_text": rca,
            "ca_text": ca,
            "pa_text": pa,
            "rca_present": bool(rca),
            "ca_present": bool(ca),
            "pa_present": bool(pa),
            "raw_task_json": task,
            "locations": [
                {
                    "list_id": item.list_id,
                    "list_name": item.list_name,
                    "folder_id": item.folder_id,
                    "folder_name": item.folder_name,
                    "is_home_location": str(item.list_id) == str(home_list_id),
                }
                for item in seen
            ],
        }
        record["ai_source_hash"] = ai_source_hash(record)
        record["record_hash"] = record_hash(record)
        records.append(record)

    records.sort(key=lambda item: (item.get("created_at") or "", item["task_id"]), reverse=True)
    return records, occurrences, failed
