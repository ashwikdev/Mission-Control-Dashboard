from __future__ import annotations

from typing import Any


def get_entity_name(
    entity: dict[str, Any],
) -> str:
    name = entity.get("name")

    if name is None:
        return "Unnamed item"

    cleaned_name = str(name).strip()

    return cleaned_name or "Unnamed item"


def get_entity_id(
    entity: dict[str, Any],
) -> str:
    entity_id = entity.get("id")

    if entity_id is None:
        raise ValueError(
            "The selected ClickUp item has no ID."
        )

    return str(entity_id)


def entity_label(
    entity: dict[str, Any],
) -> str:
    return (
        f"{get_entity_name(entity)} "
        f"— {get_entity_id(entity)}"
    )


def sort_entities(
    entities: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return sorted(
        entities,
        key=lambda entity: get_entity_name(
            entity
        ).casefold(),
    )


def build_entity_lookup(
    entities: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    return {
        entity_label(entity): entity
        for entity in entities
    }

def get_task_custom_id(
    task: dict[str, Any],
) -> str | None:
    custom_id = task.get("custom_id")

    if custom_id is None:
        return None

    cleaned_custom_id = str(custom_id).strip()

    return cleaned_custom_id or None


def task_label(
    task: dict[str, Any],
) -> str:
    task_name = get_entity_name(task)
    internal_id = get_entity_id(task)
    custom_id = get_task_custom_id(task)

    if custom_id:
        return (
            f"{task_name} — "
            f"{internal_id} "
            f"({custom_id})"
        )

    return (
        f"{task_name} — "
        f"{internal_id} "
        "(No custom ID)"
    )


def build_task_lookup(
    tasks: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    return {
        task_label(task): task
        for task in tasks
    }