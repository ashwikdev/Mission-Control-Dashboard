from datetime import date, datetime, timezone
from uuid import UUID

import pytest


def test_period_label_same_month(monkeypatch):
    # Import after the test environment has provided its local secrets module.
    from backend.main import format_period_label

    assert (
        format_period_label(date(2026, 7, 1), date(2026, 8, 1))
        == "Jul 1 - 31, 2026"
    )


def test_empty_metrics_is_frontend_safe():
    from backend.main import empty_metrics

    metric = empty_metrics()
    assert metric["count"] == 0
    assert metric["rca"] == {
        "present": 0,
        "missing": 0,
        "total": 0,
        "completion_percent": 0.0,
    }
    assert metric["all_three_present"] == 0


def test_clickup_id_validation():
    from backend.main import CreateProjectRequest

    assert CreateProjectRequest(clickup_id=" 90161216234 ").clickup_id == "90161216234"


@pytest.mark.parametrize("clickup_id", ["", "  ", "12", "abc", "12-34"])
def test_clickup_id_validation_rejects_invalid_values(clickup_id):
    from pydantic import ValidationError

    from backend.main import CreateProjectRequest

    with pytest.raises(ValidationError):
        CreateProjectRequest(clickup_id=clickup_id)


@pytest.mark.parametrize(
    ("from_date", "to_date", "expected"),
    [
        (date(2026, 7, 29), date(2026, 8, 5), "Jul 29, 2026 - Aug 4, 2026"),
        (date(2026, 7, 1), None, "From 2026-07-01"),
        (None, date(2026, 8, 1), "Before 2026-08-01"),
        (None, None, "All time"),
    ],
)
def test_period_label_variants(from_date, to_date, expected):
    from backend.main import format_period_label

    assert format_period_label(from_date, to_date) == expected


def test_response_value_mappers_are_stable():
    from backend.main import iso_or_none, json_list, location_object

    value = datetime(2026, 7, 20, 7, 31, tzinfo=timezone.utc)
    assert iso_or_none(value) == "2026-07-20T07:31:00+00:00"
    assert iso_or_none(None) is None
    assert json_list('["warning"]') == ["warning"]
    assert json_list("not json") == []
    assert json_list({"warning": True}) == []
    assert location_object({"list_id": "1"}) == {
        "folder_id": None,
        "folder_name": None,
        "list_id": "1",
        "list_name": "Unknown List",
    }


def test_metrics_mapping_is_stable():
    from backend.main import metrics_from_row

    result = metrics_from_row(
        {
            "total": 4,
            "rca_present": 3,
            "ca_present": 2,
            "pa_present": 1,
            "all_three_present": 1,
        }
    )
    assert result == {
        "count": 4,
        "rca": {"present": 3, "missing": 1, "total": 4, "completion_percent": 75.0},
        "ca": {"present": 2, "missing": 2, "total": 4, "completion_percent": 50.0},
        "pa": {"present": 1, "missing": 3, "total": 4, "completion_percent": 25.0},
        "all_three_present": 1,
    }


def test_invalid_date_range_preserves_api_error_contract():
    from backend.errors import ApiError
    from backend.main import require_valid_date_range

    with pytest.raises(ApiError) as captured:
        require_valid_date_range(date(2026, 7, 20), date(2026, 7, 20))

    assert captured.value.code == "INVALID_DATE_RANGE"
    assert captured.value.status_code == 422


def test_issue_condition_builder_preserves_sql_and_parameter_order():
    from backend.main import build_issue_conditions

    project_id = UUID("11111111-1111-1111-1111-111111111111")
    conditions, params = build_issue_conditions(
        project_id=project_id,
        from_date=date(2026, 7, 1),
        to_date=date(2026, 8, 1),
        environment="production",
        raw_status=" Open ",
        rca="present",
        ca="missing",
        pa=None,
        completion="incomplete",
        search=" Login ",
        folder_id="folder-1",
        list_id="list-1",
        include_subtasks=False,
    )

    assert conditions == [
        "i.project_id = %s",
        "i.is_reportable = TRUE",
        "i.is_subtask = FALSE",
        "i.created_at >= (%s::date AT TIME ZONE 'Asia/Kolkata')",
        "i.created_at < (%s::date AT TIME ZONE 'Asia/Kolkata')",
        "i.environment = %s",
        "LOWER(i.raw_status) = LOWER(%s)",
        "i.rca_present = TRUE",
        "i.ca_present = FALSE",
        "NOT (i.rca_present AND i.ca_present AND i.pa_present)",
        "(i.title ILIKE %s OR COALESCE(i.custom_id, '') ILIKE %s)",
        (
            "EXISTS (SELECT 1 FROM issue_locations x WHERE x.project_id = "
            "i.project_id AND x.task_id = i.task_id AND x.folder_id = %s)"
        ),
        (
            "EXISTS (SELECT 1 FROM issue_locations x WHERE x.project_id = "
            "i.project_id AND x.task_id = i.task_id AND x.list_id = %s)"
        ),
    ]
    assert params == [
        project_id,
        date(2026, 7, 1),
        date(2026, 8, 1),
        "production",
        "Open",
        "%Login%",
        "%Login%",
        "folder-1",
        "list-1",
    ]


def test_api_route_contract_is_unchanged_after_router_split():
    from backend.main import app

    paths = app.openapi()["paths"]
    actual = {
        (method.upper(), path)
        for path, operations in paths.items()
        for method in operations
    }
    assert actual == {
        ("GET", "/api/health"),
        ("GET", "/api/meta"),
        ("GET", "/api/projects"),
        ("POST", "/api/projects"),
        ("GET", "/api/projects/metrics"),
        ("GET", "/api/projects/{project_id}"),
        ("DELETE", "/api/projects/{project_id}"),
        ("GET", "/api/metrics"),
        ("GET", "/api/issues"),
        ("GET", "/api/issues/{task_id}"),
        ("GET", "/api/projects/{project_id}/issues/{task_id}/ai"),
        ("POST", "/api/projects/{project_id}/issues/{task_id}/ai-runs"),
        ("GET", "/api/ai-runs/{run_id}"),
        ("POST", "/api/projects/{project_id}/refresh"),
        ("GET", "/api/projects/{project_id}/refresh/status"),
        ("POST", "/api/refresh"),
        ("GET", "/api/refresh/status"),
    }
