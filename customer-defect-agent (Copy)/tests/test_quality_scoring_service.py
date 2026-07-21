from app.models import ReviewedField
from app.services.quality_scoring_service import (
    calculate_overall_score,
    score_corrective_action,
    score_preventive_action,
    score_rca,
)


def make_field(
    value: str | None,
) -> ReviewedField:
    return ReviewedField(
        value=value,
        source=(
            "custom_field"
            if value
            else None
        ),
        source_name="Test field",
        present=bool(value),
        documentation_status=(
            "present"
            if value
            else "empty"
        ),
    )


def test_missing_fields_score_zero() -> None:
    field = make_field(None)

    rca = score_rca(
        field,
        task_name="Example defect",
        task_description="Example description",
        custom_fields={},
    )

    ca = score_corrective_action(
        field,
        task_name="Example defect",
        task_description="Example description",
        rca_value=None,
        custom_fields={},
    )

    pa = score_preventive_action(
        field,
        task_name="Example defect",
        task_description="Example description",
        corrective_action_value=None,
        custom_fields={},
    )

    assert rca.score == 0
    assert ca.score == 0
    assert pa.score == 0


def test_detailed_rca_scores_more_than_vague_rca() -> None:
    vague = score_rca(
        make_field("Code issue"),
        task_name="Wrong school display",
        task_description=(
            "The generated paper displays "
            "the wrong school."
        ),
        custom_fields={},
    )

    detailed = score_rca(
        make_field(
            "The PDF generation service used a "
            "hardcoded default school name because "
            "the branch-specific mapping was not "
            "loaded before template rendering."
        ),
        task_name="Wrong school display",
        task_description=(
            "The generated paper displays "
            "the wrong school."
        ),
        custom_fields={},
    )

    assert detailed.score > vague.score


def test_identical_ca_and_pa_loses_distinction_points() -> None:
    value = (
        "Added validation to the school branch "
        "mapping before generating the PDF."
    )

    pa = score_preventive_action(
        make_field(value),
        task_name="Wrong school display",
        task_description="Wrong school was shown.",
        corrective_action_value=value,
        custom_fields={},
    )

    distinction = next(
        criterion
        for criterion in pa.criteria
        if criterion.name
        == "Distinct from Corrective Action"
    )

    assert distinction.passed is False
    assert distinction.points_awarded == 0


def test_overall_score_uses_weighting() -> None:
    assert calculate_overall_score(
        100,
        50,
        50,
    ) == 70