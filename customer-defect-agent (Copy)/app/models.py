from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class QualityCriterion:
    name: str
    passed: bool
    points_awarded: int
    maximum_points: int
    explanation: str


@dataclass
class FieldQualityReview:
    score: int
    maximum_score: int
    rating: str
    criteria: list[QualityCriterion] = field(
        default_factory=list
    )
    findings: list[str] = field(
        default_factory=list
    )


@dataclass
class ReviewedField:
    value: str | None
    source: str | None
    source_name: str | None
    present: bool
    documentation_status: str
    quality: FieldQualityReview | None = None


@dataclass
class TaskReview:
    task_id: str
    task_name: str
    task_url: str | None

    status: str | None
    priority: str | None
    description: str

    root_cause_analysis: ReviewedField
    corrective_action: ReviewedField
    preventive_action: ReviewedField

    rca_quality_score: int
    corrective_action_quality_score: int
    preventive_action_quality_score: int
    overall_quality_score: int

    findings: list[str] = field(
        default_factory=list
    )

    custom_fields: dict[str, Any] = field(
        default_factory=dict
    )