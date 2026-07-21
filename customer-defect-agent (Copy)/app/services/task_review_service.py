from __future__ import annotations

from typing import Any

from app.clickup.parser import (
    CA_FIELD_NAMES,
    PA_FIELD_NAMES,
    RCA_FIELD_NAMES,
    custom_fields_to_dictionary,
    extract_actions_from_description,
    find_named_field,
)
from app.models import ReviewedField, TaskReview
from app.services.quality_scoring_service import (
    calculate_overall_score,
    score_corrective_action,
    score_preventive_action,
    score_rca,
)


VAGUE_VALUES = {
    "fixed",
    "resolved",
    "done",
    "code issue",
    "bug",
    "bug fixed",
    "developer mistake",
    "human error",
    "not applicable",
    "n/a",
    "na",
    "none",
    "unknown",
}


def clean_optional_text(
    value: Any,
) -> str | None:
    if value is None:
        return None

    text = str(value).strip()

    return text or None


def get_status(
    task: dict[str, Any],
) -> str | None:
    status = task.get("status")

    if isinstance(status, dict):
        return clean_optional_text(
            status.get("status")
        )

    return clean_optional_text(status)


def get_priority(
    task: dict[str, Any],
) -> str | None:
    priority = task.get("priority")

    if isinstance(priority, dict):
        return clean_optional_text(
            priority.get("priority")
        )

    return clean_optional_text(priority)


def documentation_status(
    value: str | None,
) -> str:
    if not value:
        return "missing"

    normalized = value.strip().casefold()

    if normalized in VAGUE_VALUES:
        return "too_vague"

    if len(value.strip()) < 20:
        return "possibly_too_brief"

    return "present"


def build_reviewed_field(
    *,
    custom_value: str | None,
    custom_field_name: str | None,
    description_value: str | None,
) -> ReviewedField:
    if custom_value:
        return ReviewedField(
            value=custom_value,
            source="custom_field",
            source_name=custom_field_name,
            present=True,
            documentation_status=(
                documentation_status(custom_value)
            ),
        )

    if description_value:
        return ReviewedField(
            value=description_value,
            source="task_description",
            source_name=None,
            present=True,
            documentation_status=(
                documentation_status(
                    description_value
                )
            ),
        )

    if custom_field_name:
        return ReviewedField(
            value=None,
            source="custom_field",
            source_name=custom_field_name,
            present=False,
            documentation_status="empty",
        )

    return ReviewedField(
        value=None,
        source=None,
        source_name=None,
        present=False,
        documentation_status="not_found",
    )


def field_status_finding(
    label: str,
    field: ReviewedField,
) -> str | None:
    if field.documentation_status == "empty":
        return (
            f"{label} field exists but has no value."
        )

    if field.documentation_status == "not_found":
        return (
            f"{label} field was not found."
        )

    if field.documentation_status == "too_vague":
        return (
            f"{label} is present but too vague "
            "to support a useful review."
        )

    if (
        field.documentation_status
        == "possibly_too_brief"
    ):
        return (
            f"{label} is present but may need "
            "more implementation detail."
        )

    return None


def review_task(
    task: dict[str, Any],
) -> TaskReview:
    custom_fields = custom_fields_to_dictionary(
        task
    )

    custom_rca, rca_field_name = find_named_field(
        custom_fields,
        RCA_FIELD_NAMES,
    )

    custom_ca, ca_field_name = find_named_field(
        custom_fields,
        CA_FIELD_NAMES,
    )

    custom_pa, pa_field_name = find_named_field(
        custom_fields,
        PA_FIELD_NAMES,
    )

    description = (
        task.get("markdown_description")
        or task.get("description")
        or ""
    )

    description_actions = (
        extract_actions_from_description(
            description
        )
    )

    rca = build_reviewed_field(
        custom_value=custom_rca,
        custom_field_name=rca_field_name,
        description_value=(
            description_actions["rca"]
        ),
    )

    ca = build_reviewed_field(
        custom_value=custom_ca,
        custom_field_name=ca_field_name,
        description_value=(
            description_actions["ca"]
        ),
    )

    pa = build_reviewed_field(
        custom_value=custom_pa,
        custom_field_name=pa_field_name,
        description_value=(
            description_actions["pa"]
        ),
    )

    task_name = str(
        task.get("name")
        or "Unnamed task"
    )

    rca_quality = score_rca(
        rca,
        task_name=task_name,
        task_description=description,
        custom_fields=custom_fields,
    )

    ca_quality = score_corrective_action(
        ca,
        task_name=task_name,
        task_description=description,
        rca_value=rca.value,
        custom_fields=custom_fields,
    )

    pa_quality = score_preventive_action(
        pa,
        task_name=task_name,
        task_description=description,
        corrective_action_value=ca.value,
        custom_fields=custom_fields,
    )

    rca.quality = rca_quality
    ca.quality = ca_quality
    pa.quality = pa_quality

    overall_score = calculate_overall_score(
        rca_quality.score,
        ca_quality.score,
        pa_quality.score,
    )

    findings: list[str] = []

    for label, reviewed_field in [
        ("RCA", rca),
        ("Corrective Action", ca),
        ("Preventive Action", pa),
    ]:
        finding = field_status_finding(
            label,
            reviewed_field,
        )

        if finding:
            findings.append(finding)

    if (
        ca.value
        and pa.value
        and ca.value.casefold().strip()
        == pa.value.casefold().strip()
    ):
        findings.append(
            "Corrective Action and Preventive Action "
            "are identical. Corrective Action should "
            "resolve the current issue, while "
            "Preventive Action should reduce recurrence."
        )

    if not findings:
        findings.append(
            "RCA, Corrective Action, and Preventive "
            "Action are present. Review their individual "
            "quality scores for detailed feedback."
        )

    return TaskReview(
        task_id=str(task.get("id", "")),
        task_name=task_name,
        task_url=clean_optional_text(
            task.get("url")
        ),
        status=get_status(task),
        priority=get_priority(task),
        description=description,
        root_cause_analysis=rca,
        corrective_action=ca,
        preventive_action=pa,
        rca_quality_score=rca_quality.score,
        corrective_action_quality_score=(
            ca_quality.score
        ),
        preventive_action_quality_score=(
            pa_quality.score
        ),
        overall_quality_score=overall_score,
        findings=findings,
        custom_fields=custom_fields,
    )