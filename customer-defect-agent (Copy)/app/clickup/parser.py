from __future__ import annotations

import re
from typing import Any


RCA_FIELD_NAMES = {
    "rca",
    "root cause",
    "root cause analysis",
}

CA_FIELD_NAMES = {
    "ca",
    "corrective action",
    "corrective actions",
    "correction",
    "correction taken",
}

PA_FIELD_NAMES = {
    "pa",
    "preventive action",
    "preventative action",
    "preventive actions",
    "preventative actions",
    "recurrence prevention",
}


def normalize_field_name(
    value: str,
) -> str:
    normalized = value.strip().casefold()

    normalized = re.sub(
        r"[_\-–—]+",
        " ",
        normalized,
    )

    normalized = re.sub(
        r"[():]+",
        " ",
        normalized,
    )

    normalized = re.sub(
        r"\s+",
        " ",
        normalized,
    )

    return normalized.strip()


def decode_dropdown_value(
    field: dict[str, Any],
    value: Any,
) -> Any:
    options = (
        field.get("type_config", {})
        .get("options", [])
    )

    for option in options:
        option_id = option.get("id")
        option_order = option.get("orderindex")

        if value == option_id or value == option_order:
            return (
                option.get("name")
                or option.get("label")
                or value
            )

    return value


def decode_labels_value(
    field: dict[str, Any],
    value: Any,
) -> list[Any]:
    if not isinstance(value, list):
        return [value] if value is not None else []

    options = (
        field.get("type_config", {})
        .get("options", [])
    )

    option_names: dict[Any, Any] = {}

    for option in options:
        option_id = option.get("id")

        option_names[option_id] = (
            option.get("label")
            or option.get("name")
            or option_id
        )

    return [
        option_names.get(item, item)
        for item in value
    ]


def decode_users_value(
    value: Any,
) -> list[str]:
    if not isinstance(value, list):
        return [str(value)]

    decoded_users: list[str] = []

    for user in value:
        if isinstance(user, dict):
            decoded_users.append(
                user.get("username")
                or user.get("email")
                or str(user.get("id"))
            )
        else:
            decoded_users.append(str(user))

    return decoded_users


def decode_custom_field_value(
    field: dict[str, Any],
) -> Any:
    value = field.get("value")

    if value is None:
        return None

    field_type = field.get("type")

    if field_type == "drop_down":
        return decode_dropdown_value(
            field,
            value,
        )

    if field_type == "labels":
        return decode_labels_value(
            field,
            value,
        )

    if field_type == "users":
        return decode_users_value(value)

    return value


def custom_fields_to_dictionary(
    task: dict[str, Any],
) -> dict[str, Any]:
    result: dict[str, Any] = {}

    for field in task.get(
        "custom_fields",
        [],
    ):
        field_name = field.get("name")

        if not field_name:
            continue

        result[str(field_name)] = (
            decode_custom_field_value(field)
        )

    return result


def find_named_field(
    custom_fields: dict[str, Any],
    accepted_names: set[str],
) -> tuple[str | None, str | None]:
    for field_name, value in custom_fields.items():
        normalized_name = normalize_field_name(
            field_name
        )

        if normalized_name not in accepted_names:
            continue

        if value in (None, "", []):
            return None, field_name

        if isinstance(value, list):
            cleaned_value = ", ".join(
                str(item)
                for item in value
            )
        else:
            cleaned_value = str(value).strip()

        return cleaned_value or None, field_name

    return None, None
def extract_description_section(
    description: str,
    start_labels: list[str],
    stop_labels: list[str],
) -> str | None:
    if not description.strip():
        return None

    start_expression = "|".join(
        re.escape(label)
        for label in start_labels
    )

    stop_expression = "|".join(
        re.escape(label)
        for label in stop_labels
    )

    pattern = re.compile(
        rf"""
        ^\s*(?:{start_expression})\s*:?\s*
        (.*?)
        (?=
            ^\s*(?:{stop_expression})\s*:?
            |
            \Z
        )
        """,
        flags=(
            re.IGNORECASE
            | re.MULTILINE
            | re.VERBOSE
            | re.DOTALL
        ),
    )

    match = pattern.search(description)

    if match is None:
        return None

    value = match.group(1).strip()

    return value or None

def extract_actions_from_description(
    description: str,
) -> dict[str, str | None]:
    rca = extract_description_section(
        description=description,
        start_labels=[
            "RCA",
            "Root Cause",
            "Root Cause Analysis",
        ],
        stop_labels=[
            "CA",
            "Corrective Action",
            "Correction",
            "PA",
            "Preventive Action",
            "Preventative Action",
        ],
    )

    ca = extract_description_section(
        description=description,
        start_labels=[
            "CA",
            "Corrective Action",
            "Correction",
        ],
        stop_labels=[
            "RCA",
            "Root Cause",
            "PA",
            "Preventive Action",
            "Preventative Action",
        ],
    )

    pa = extract_description_section(
        description=description,
        start_labels=[
            "PA",
            "Preventive Action",
            "Preventative Action",
        ],
        stop_labels=[
            "RCA",
            "Root Cause",
            "CA",
            "Corrective Action",
            "Correction",
        ],
    )

    return {
        "rca": rca,
        "ca": ca,
        "pa": pa,
    }