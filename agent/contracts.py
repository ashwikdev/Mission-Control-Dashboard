"""Validated input and output contracts for issue analysis."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

AnalysisRating = Literal["excellent", "good", "needs_improvement", "poor", "missing"]


class IssueLocationContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    folder: str | None = None
    list: str | None = None


class IssueAnalysisContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    task_id: str
    custom_id: str | None = None
    title: str
    description: str = ""
    environment: str | None = None
    status: str | None = None
    priority: str | None = None
    rca: str | None = None
    ca: str | None = None
    pa: str | None = None
    location: IssueLocationContext = Field(default_factory=IssueLocationContext)
    supporting_fields: dict[str, Any] = Field(default_factory=dict)


class FieldAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    applicable: bool
    deterministic_score: int = Field(ge=0, le=100)
    score: int = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    rating: AnalysisRating
    summary: str
    strengths: list[str]
    weaknesses: list[str]
    missing_information: list[str]
    suggested_text: str | None
    technical_validation_status: Literal["not_performed", "insufficient_evidence"]


class AnalysisFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rca: FieldAssessment
    ca: FieldAssessment
    pa: FieldAssessment


class IssueAnalysisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_summary: str
    overall_score: int = Field(ge=0, le=100)
    overall_confidence: float = Field(ge=0, le=1)
    fields: AnalysisFields
    cross_field_findings: list[str]
    recommended_tests: list[str]
    important_limitation: str
