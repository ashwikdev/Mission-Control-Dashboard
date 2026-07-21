from __future__ import annotations

import re
from dataclasses import dataclass

from app.models import (
    FieldQualityReview,
    QualityCriterion,
    ReviewedField,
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
    "issue fixed",
    "changes done",
}


CAUSE_TERMS = {
    "because",
    "caused",
    "cause",
    "due to",
    "resulted from",
    "occurred because",
    "failed because",
    "missing",
    "incorrect",
    "invalid",
    "not handled",
    "not validated",
    "not configured",
    "hardcoded",
    "race condition",
    "timeout",
    "null",
    "exception",
    "mismatch",
}


SYMPTOM_TERMS = {
    "error",
    "wrong",
    "failed",
    "failure",
    "not working",
    "issue",
    "problem",
    "incorrect display",
    "unable",
}


CONCRETE_COMPONENT_TERMS = {
    "api",
    "database",
    "query",
    "service",
    "controller",
    "function",
    "method",
    "class",
    "module",
    "component",
    "configuration",
    "cache",
    "template",
    "validation",
    "branch",
    "school",
    "request",
    "response",
    "mapping",
    "file",
    "job",
    "scheduler",
    "frontend",
    "backend",
}


ACTION_TERMS = {
    "add",
    "added",
    "change",
    "changed",
    "correct",
    "corrected",
    "fix",
    "fixed",
    "implement",
    "implemented",
    "modify",
    "modified",
    "remove",
    "removed",
    "replace",
    "replaced",
    "update",
    "updated",
    "validate",
    "validated",
    "configure",
    "configured",
    "deploy",
    "deployed",
    "restore",
    "restored",
}


VERIFICATION_TERMS = {
    "tested",
    "verified",
    "validated",
    "confirmed",
    "uat",
    "production verified",
    "unit test",
    "integration test",
    "regression test",
    "test case",
    "reviewed",
}


PREVENTION_TERMS = {
    "automated test",
    "unit test",
    "integration test",
    "regression test",
    "test case",
    "validation",
    "monitoring",
    "alert",
    "code review",
    "checklist",
    "standard",
    "guideline",
    "lint",
    "static analysis",
    "quality gate",
    "constraint",
    "guard",
    "logging",
    "documentation",
    "training",
    "process",
    "review",
}


IMMEDIATE_FIX_TERMS = {
    "fixed",
    "changed",
    "updated",
    "corrected",
    "replaced",
    "removed",
    "deployed",
}


@dataclass(frozen=True)
class TextFeatures:
    text: str
    normalized: str
    word_count: int
    character_count: int


def get_text_features(
    value: str | None,
) -> TextFeatures:
    text = (value or "").strip()

    normalized = re.sub(
        r"\s+",
        " ",
        text.casefold(),
    )

    words = re.findall(
        r"[a-zA-Z0-9_]+",
        text,
    )

    return TextFeatures(
        text=text,
        normalized=normalized,
        word_count=len(words),
        character_count=len(text),
    )


def contains_any(
    normalized_text: str,
    terms: set[str],
) -> bool:
    return any(
        term in normalized_text
        for term in terms
    )


def is_vague(
    features: TextFeatures,
) -> bool:
    if not features.text:
        return False

    if features.normalized in VAGUE_VALUES:
        return True

    if (
        features.word_count <= 3
        and features.character_count < 25
    ):
        return True

    return False


def quality_rating(
    score: int,
) -> str:
    if score >= 85:
        return "Excellent"

    if score >= 70:
        return "Good"

    if score >= 50:
        return "Needs improvement"

    if score > 0:
        return "Poor"

    return "Missing"


def add_criterion(
    criteria: list[QualityCriterion],
    *,
    name: str,
    passed: bool,
    maximum_points: int,
    explanation_when_passed: str,
    explanation_when_failed: str,
) -> int:
    points_awarded = (
        maximum_points
        if passed
        else 0
    )

    criteria.append(
        QualityCriterion(
            name=name,
            passed=passed,
            points_awarded=points_awarded,
            maximum_points=maximum_points,
            explanation=(
                explanation_when_passed
                if passed
                else explanation_when_failed
            ),
        )
    )

    return points_awarded


def score_rca(
    field: ReviewedField,
    *,
    task_name: str,
    task_description: str,
    custom_fields: dict[str, object],
) -> FieldQualityReview:
    features = get_text_features(field.value)

    criteria: list[QualityCriterion] = []
    findings: list[str] = []
    score = 0

    score += add_criterion(
        criteria,
        name="Value provided",
        passed=field.present and bool(features.text),
        maximum_points=20,
        explanation_when_passed=(
            "An RCA value is present."
        ),
        explanation_when_failed=(
            "The RCA field is empty or was not found."
        ),
    )

    has_detail = (
        features.word_count >= 12
        and features.character_count >= 60
    )

    score += add_criterion(
        criteria,
        name="Sufficient detail",
        passed=has_detail,
        maximum_points=15,
        explanation_when_passed=(
            "The RCA contains enough text to explain "
            "the issue in useful detail."
        ),
        explanation_when_failed=(
            "The RCA may be too brief to describe the "
            "underlying cause clearly."
        ),
    )

    not_vague = (
        bool(features.text)
        and not is_vague(features)
    )

    score += add_criterion(
        criteria,
        name="Specific rather than vague",
        passed=not_vague,
        maximum_points=15,
        explanation_when_passed=(
            "The RCA is more specific than a generic "
            "statement such as 'code issue' or "
            "'human error'."
        ),
        explanation_when_failed=(
            "The RCA is missing or too vague."
        ),
    )

    contains_cause = contains_any(
        features.normalized,
        CAUSE_TERMS,
    )

    score += add_criterion(
        criteria,
        name="Explains a cause",
        passed=contains_cause,
        maximum_points=20,
        explanation_when_passed=(
            "The RCA contains language indicating an "
            "underlying cause or failed condition."
        ),
        explanation_when_failed=(
            "The RCA does not clearly explain why the "
            "problem occurred."
        ),
    )

    contains_component = contains_any(
        features.normalized,
        CONCRETE_COMPONENT_TERMS,
    )

    score += add_criterion(
        criteria,
        name="Mentions a concrete area",
        passed=contains_component,
        maximum_points=15,
        explanation_when_passed=(
            "The RCA refers to a concrete component, "
            "system area, configuration, or process."
        ),
        explanation_when_failed=(
            "The RCA does not identify a concrete "
            "system or process area."
        ),
    )

    symptom_only = (
        bool(features.text)
        and contains_any(
            features.normalized,
            SYMPTOM_TERMS,
        )
        and not contains_cause
    )

    explains_enablement = (
        bool(features.text)
        and not symptom_only
        and (
            contains_cause
            or features.word_count >= 20
        )
    )

    score += add_criterion(
        criteria,
        name="Goes beyond the symptom",
        passed=explains_enablement,
        maximum_points=15,
        explanation_when_passed=(
            "The RCA goes beyond repeating the task "
            "symptom and attempts to explain why it "
            "became possible."
        ),
        explanation_when_failed=(
            "The RCA appears to repeat the symptom or "
            "does not explain why the issue was possible."
        ),
    )

    if not field.present:
        findings.append(
            "RCA is not available for scoring."
        )
    else:
        for criterion in criteria:
            if not criterion.passed:
                findings.append(
                    criterion.explanation
                )

    return FieldQualityReview(
        score=max(0, min(score, 100)),
        maximum_score=100,
        rating=quality_rating(score),
        criteria=criteria,
        findings=findings,
    )


def score_corrective_action(
    field: ReviewedField,
    *,
    task_name: str,
    task_description: str,
    rca_value: str | None,
    custom_fields: dict[str, object],
) -> FieldQualityReview:
    features = get_text_features(field.value)

    criteria: list[QualityCriterion] = []
    findings: list[str] = []
    score = 0

    score += add_criterion(
        criteria,
        name="Value provided",
        passed=field.present and bool(features.text),
        maximum_points=20,
        explanation_when_passed=(
            "A Corrective Action value is present."
        ),
        explanation_when_failed=(
            "The Corrective Action field is empty or "
            "was not found."
        ),
    )

    has_detail = (
        features.word_count >= 8
        and features.character_count >= 40
    )

    score += add_criterion(
        criteria,
        name="Sufficient detail",
        passed=has_detail,
        maximum_points=15,
        explanation_when_passed=(
            "The Corrective Action contains useful "
            "implementation detail."
        ),
        explanation_when_failed=(
            "The Corrective Action may be too brief."
        ),
    )

    not_vague = (
        bool(features.text)
        and not is_vague(features)
    )

    score += add_criterion(
        criteria,
        name="Specific rather than vague",
        passed=not_vague,
        maximum_points=15,
        explanation_when_passed=(
            "The Corrective Action is specific enough "
            "to be reviewed."
        ),
        explanation_when_failed=(
            "The Corrective Action is missing or vague."
        ),
    )

    contains_action = contains_any(
        features.normalized,
        ACTION_TERMS,
    )

    score += add_criterion(
        criteria,
        name="Describes a concrete action",
        passed=contains_action,
        maximum_points=20,
        explanation_when_passed=(
            "The entry describes an action taken or "
            "proposed to correct the current issue."
        ),
        explanation_when_failed=(
            "The entry does not clearly state what was "
            "changed or should be changed."
        ),
    )

    task_terms = set(
        re.findall(
            r"[a-zA-Z0-9_]+",
            (
                task_name
                + " "
                + task_description
                + " "
                + (rca_value or "")
            ).casefold(),
        )
    )

    ca_terms = set(
        re.findall(
            r"[a-zA-Z0-9_]+",
            features.normalized,
        )
    )

    overlap = task_terms.intersection(
        ca_terms
    )

    directly_related = (
        len(overlap) >= 2
        or contains_component
        if (
            contains_component := contains_any(
                features.normalized,
                CONCRETE_COMPONENT_TERMS,
            )
        )
        else len(overlap) >= 2
    )

    score += add_criterion(
        criteria,
        name="Related to the reported issue",
        passed=directly_related,
        maximum_points=20,
        explanation_when_passed=(
            "The Corrective Action appears related to "
            "the task, its described symptom, or RCA."
        ),
        explanation_when_failed=(
            "The relationship between the Corrective "
            "Action and the reported issue is unclear."
        ),
    )

    has_verification = contains_any(
        features.normalized,
        VERIFICATION_TERMS,
    )

    score += add_criterion(
        criteria,
        name="Includes verification evidence",
        passed=has_verification,
        maximum_points=10,
        explanation_when_passed=(
            "The entry mentions testing, verification, "
            "or confirmation."
        ),
        explanation_when_failed=(
            "The entry does not say how the correction "
            "was tested or verified."
        ),
    )

    if not field.present:
        findings.append(
            "Corrective Action is not available for scoring."
        )
    else:
        for criterion in criteria:
            if not criterion.passed:
                findings.append(
                    criterion.explanation
                )

    return FieldQualityReview(
        score=max(0, min(score, 100)),
        maximum_score=100,
        rating=quality_rating(score),
        criteria=criteria,
        findings=findings,
    )


def score_preventive_action(
    field: ReviewedField,
    *,
    task_name: str,
    task_description: str,
    corrective_action_value: str | None,
    custom_fields: dict[str, object],
) -> FieldQualityReview:
    features = get_text_features(field.value)

    criteria: list[QualityCriterion] = []
    findings: list[str] = []
    score = 0

    score += add_criterion(
        criteria,
        name="Value provided",
        passed=field.present and bool(features.text),
        maximum_points=20,
        explanation_when_passed=(
            "A Preventive Action value is present."
        ),
        explanation_when_failed=(
            "The Preventive Action field is empty or "
            "was not found."
        ),
    )

    has_detail = (
        features.word_count >= 8
        and features.character_count >= 40
    )

    score += add_criterion(
        criteria,
        name="Sufficient detail",
        passed=has_detail,
        maximum_points=15,
        explanation_when_passed=(
            "The Preventive Action contains useful detail."
        ),
        explanation_when_failed=(
            "The Preventive Action may be too brief."
        ),
    )

    not_vague = (
        bool(features.text)
        and not is_vague(features)
    )

    score += add_criterion(
        criteria,
        name="Specific rather than vague",
        passed=not_vague,
        maximum_points=15,
        explanation_when_passed=(
            "The Preventive Action is specific enough "
            "to be reviewed."
        ),
        explanation_when_failed=(
            "The Preventive Action is missing or vague."
        ),
    )

    contains_prevention = contains_any(
        features.normalized,
        PREVENTION_TERMS,
    )

    score += add_criterion(
        criteria,
        name="Contains a preventive control",
        passed=contains_prevention,
        maximum_points=20,
        explanation_when_passed=(
            "The entry proposes a control such as "
            "testing, validation, monitoring, review, "
            "or a process improvement."
        ),
        explanation_when_failed=(
            "The entry does not identify a clear "
            "recurrence-prevention control."
        ),
    )

    only_immediate_fix = (
        contains_any(
            features.normalized,
            IMMEDIATE_FIX_TERMS,
        )
        and not contains_prevention
    )

    prevention_not_just_fix = (
        bool(features.text)
        and not only_immediate_fix
    )

    score += add_criterion(
        criteria,
        name="Prevents recurrence",
        passed=prevention_not_just_fix,
        maximum_points=20,
        explanation_when_passed=(
            "The entry is not limited to describing "
            "the immediate correction."
        ),
        explanation_when_failed=(
            "The entry appears to repeat the immediate "
            "fix instead of preventing recurrence."
        ),
    )

    ca_normalized = (
        corrective_action_value or ""
    ).strip().casefold()

    distinct_from_ca = (
        bool(features.text)
        and (
            not ca_normalized
            or features.normalized
            != ca_normalized
        )
    )

    score += add_criterion(
        criteria,
        name="Distinct from Corrective Action",
        passed=distinct_from_ca,
        maximum_points=10,
        explanation_when_passed=(
            "The Preventive Action is distinct from "
            "the immediate Corrective Action."
        ),
        explanation_when_failed=(
            "The Preventive Action is identical to the "
            "Corrective Action or is missing."
        ),
    )

    if not field.present:
        findings.append(
            "Preventive Action is not available for scoring."
        )
    else:
        for criterion in criteria:
            if not criterion.passed:
                findings.append(
                    criterion.explanation
                )

    return FieldQualityReview(
        score=max(0, min(score, 100)),
        maximum_score=100,
        rating=quality_rating(score),
        criteria=criteria,
        findings=findings,
    )


def calculate_overall_score(
    rca_score: int,
    corrective_action_score: int,
    preventive_action_score: int,
) -> int:
    weighted_score = (
        rca_score * 0.40
        + corrective_action_score * 0.30
        + preventive_action_score * 0.30
    )

    return round(weighted_score)