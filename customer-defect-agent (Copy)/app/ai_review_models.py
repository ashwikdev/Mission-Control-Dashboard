from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


QualityRating = Literal[
    "excellent",
    "good",
    "needs_improvement",
    "poor",
    "missing",
]


TechnicalValidationStatus = Literal[
    "not_performed",
    "insufficient_evidence",
]


ConfidenceLevel = Literal[
    "low",
    "medium",
    "high",
]


class AIFieldAssessment(BaseModel):
    """
    Structured documentation-quality assessment for one field.

    Every property is required because Codex Structured Outputs
    requires every key in properties to also appear in required.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    score: int = Field(
        ge=0,
        le=100,
        description=(
            "Documentation quality score from 0 to 100. "
            "This must not be presented as a technical "
            "correctness score."
        ),
    )

    rating: QualityRating = Field(
        description=(
            "Documentation-quality rating for this field."
        ),
    )

    summary: str = Field(
        description=(
            "Concise assessment of the field's "
            "documentation quality."
        ),
    )

    strengths: list[str] = Field(
        description=(
            "Specific strengths supported by the provided "
            "ClickUp information. Return an empty list when "
            "there are no documented strengths."
        ),
    )

    weaknesses: list[str] = Field(
        description=(
            "Specific weaknesses supported by the provided "
            "ClickUp information. Return an empty list when "
            "there are no weaknesses."
        ),
    )

    missing_information: list[str] = Field(
        description=(
            "Questions or explicitly stated unknowns needed "
            "for a stronger assessment. Technical gaps should "
            "normally be written as questions and must not be "
            "presented as confirmed facts. Return an empty list "
            "when no information is missing."
        ),
    )

    suggested_improvement: str | None = Field(
        description=(
            "A better documentation version or template. "
            "It must not invent unsupported technical facts. "
            "When evidence is missing, use square-bracket "
            "placeholders instead of filling in an assumed "
            "cause. Return null only when no improvement is "
            "needed."
        ),
    )

    technical_validation_status: TechnicalValidationStatus = Field(
        description=(
            "Whether technical validation was performed. "
            "For ClickUp-only reviews, use not_performed."
        ),
    )


class AITaskAssessment(BaseModel):
    """
    Complete structured documentation-quality assessment.

    Every property is required for Codex Structured Outputs.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    task_summary: str = Field(
        description=(
            "Concise summary of the supplied ClickUp task."
        ),
    )

    # Do not wrap these three nested-model fields in Field(...).
    # Pydantic generates a $ref for each one, and Codex rejects
    # sibling keywords such as description next to a $ref.
    rca: AIFieldAssessment

    corrective_action: AIFieldAssessment

    preventive_action: AIFieldAssessment

    cross_field_consistency_findings: list[str] = Field(
        description=(
            "Consistency findings across RCA, Corrective "
            "Action, and Preventive Action. Return an empty "
            "list when no findings are present."
        ),
    )

    unanswered_questions: list[str] = Field(
        description=(
            "Questions that must be answered to improve the "
            "documentation. Return an empty list when there "
            "are no unanswered questions."
        ),
    )

    overall_documentation_assessment: str = Field(
        description=(
            "Overall assessment of the ClickUp documentation "
            "quality without claiming technical correctness."
        ),
    )

    confidence: ConfidenceLevel = Field(
        description=(
            "Confidence in the documentation-quality "
            "assessment based only on the supplied data."
        ),
    )

    important_limitation: str = Field(
        description=(
            "Must explain that repository code, logs, tests, "
            "database evidence, and runtime evidence have not "
            "yet been reviewed."
        ),
    )