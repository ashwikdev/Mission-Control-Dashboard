from __future__ import annotations

from datetime import date
from typing import Any, Literal
from uuid import UUID

from .config import REPORTING_TIMEZONE
from .errors import ApiError

EnvironmentFilter = Literal["production", "uat"]
PresenceFilter = Literal["present", "missing"]
CompletionFilter = Literal["complete", "incomplete"]
SortFilter = Literal["-created_at", "created_at", "status", "completeness", "title"]

SORT_SQL = {
    "-created_at": "i.created_at DESC NULLS LAST, i.task_id ASC",
    "created_at": "i.created_at ASC NULLS LAST, i.task_id ASC",
    "status": "i.raw_status ASC NULLS LAST, i.created_at DESC NULLS LAST, i.task_id ASC",
    "completeness": (
        "(i.rca_present::int + i.ca_present::int + i.pa_present::int) DESC, "
        "i.created_at DESC NULLS LAST, i.task_id ASC"
    ),
    "title": "i.title ASC, i.task_id ASC",
}


def require_valid_date_range(from_date: date | None, to_date: date | None) -> None:
    if from_date and to_date and to_date <= from_date:
        raise ApiError(
            "INVALID_DATE_RANGE",
            "The 'to' date must be later than the 'from' date.",
            422,
        )


def append_date_conditions(
    conditions: list[str],
    params: list[Any],
    from_date: date | None,
    to_date: date | None,
    column: str = "i.created_at",
) -> None:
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


def build_issue_conditions(
    *,
    project_id: UUID,
    from_date: date | None,
    to_date: date | None,
    environment: EnvironmentFilter | None,
    raw_status: str | None,
    rca: PresenceFilter | None,
    ca: PresenceFilter | None,
    pa: PresenceFilter | None,
    completion: CompletionFilter | None,
    search: str | None,
    folder_id: str | None,
    list_id: str | None,
    include_subtasks: bool,
) -> tuple[list[str], list[Any]]:
    require_valid_date_range(from_date, to_date)
    conditions = ["i.project_id = %s", "i.is_reportable = TRUE"]
    params: list[Any] = [project_id]
    if not include_subtasks:
        conditions.append("i.is_subtask = FALSE")
    append_date_conditions(conditions, params, from_date, to_date)
    if environment:
        conditions.append("i.environment = %s")
        params.append(environment)
    if raw_status:
        conditions.append("LOWER(i.raw_status) = LOWER(%s)")
        params.append(raw_status.strip())
    for value, column in (
        (rca, "i.rca_present"),
        (ca, "i.ca_present"),
        (pa, "i.pa_present"),
    ):
        if value == "present":
            conditions.append(f"{column} = TRUE")
        elif value == "missing":
            conditions.append(f"{column} = FALSE")
    if completion == "complete":
        conditions.append("i.rca_present AND i.ca_present AND i.pa_present")
    elif completion == "incomplete":
        conditions.append("NOT (i.rca_present AND i.ca_present AND i.pa_present)")
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append("(i.title ILIKE %s OR COALESCE(i.custom_id, '') ILIKE %s)")
        params.extend([pattern, pattern])
    if folder_id:
        conditions.append(
            "EXISTS (SELECT 1 FROM issue_locations x WHERE x.project_id = "
            "i.project_id AND x.task_id = i.task_id AND x.folder_id = %s)"
        )
        params.append(folder_id)
    if list_id:
        conditions.append(
            "EXISTS (SELECT 1 FROM issue_locations x WHERE x.project_id = "
            "i.project_id AND x.task_id = i.task_id AND x.list_id = %s)"
        )
        params.append(list_id)
    return conditions, params
