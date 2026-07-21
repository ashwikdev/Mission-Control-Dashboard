"""Deterministic documentation-quality signals adapted from the prototype."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..contracts import IssueAnalysisContext

VAGUE = {"fixed", "resolved", "done", "code issue", "bug", "bug fixed", "human error", "n/a", "na", "none", "unknown"}
CAUSE_TERMS = {"because", "caused", "cause", "due to", "missing", "incorrect", "invalid", "not handled", "hardcoded", "timeout", "null", "exception", "mismatch"}
ACTION_TERMS = {"add", "added", "change", "changed", "fix", "fixed", "implement", "implemented", "remove", "removed", "replace", "replaced", "update", "updated", "validate", "validated"}
VERIFICATION_TERMS = {"tested", "verified", "validated", "confirmed", "uat", "unit test", "integration test", "regression test"}
PREVENTION_TERMS = {"test", "validation", "monitoring", "alert", "code review", "checklist", "standard", "lint", "quality gate", "constraint", "guard", "documentation", "training", "process"}
COMPONENT_TERMS = {"api", "database", "query", "service", "controller", "function", "class", "module", "component", "configuration", "cache", "frontend", "backend"}


@dataclass(frozen=True)
class DeterministicFieldScore:
    score: int
    rating: str
    strengths: tuple[str, ...]
    weaknesses: tuple[str, ...]


def _features(value: str | None) -> tuple[str, int, int]:
    text = (value or "").strip()
    return " ".join(text.casefold().split()), len(re.findall(r"[a-zA-Z0-9_]+", text)), len(text)


def _contains(text: str, terms: set[str]) -> bool:
    return any(term in text for term in terms)


def _rating(score: int) -> str:
    if score >= 85:
        return "excellent"
    if score >= 70:
        return "good"
    if score >= 50:
        return "needs_improvement"
    return "poor" if score else "missing"


def _result(score: int, checks: list[tuple[bool, str]]) -> DeterministicFieldScore:
    bounded = max(0, min(score, 100))
    return DeterministicFieldScore(
        score=bounded,
        rating=_rating(bounded),
        strengths=tuple(label for passed, label in checks if passed),
        weaknesses=tuple(label for passed, label in checks if not passed),
    )


def score_rca(value: str | None) -> DeterministicFieldScore:
    text, words, characters = _features(value)
    if not text:
        return _result(0, [(False, "Root cause documentation is missing.")])
    checks = [
        (words >= 12 and characters >= 60, "Provides sufficient detail."),
        (text not in VAGUE and not (words <= 3 and characters < 25), "Uses specific language."),
        (_contains(text, CAUSE_TERMS), "Explains an underlying cause or failed condition."),
        (_contains(text, COMPONENT_TERMS), "Identifies a concrete system or process area."),
    ]
    return _result(20 + sum(points for (passed, _), points in zip(checks, (20, 20, 25, 15)) if passed), checks)


def score_ca(value: str | None) -> DeterministicFieldScore:
    text, words, characters = _features(value)
    if not text:
        return _result(0, [(False, "Corrective action documentation is missing.")])
    checks = [
        (words >= 8 and characters >= 40, "Provides implementation detail."),
        (text not in VAGUE, "Uses specific language."),
        (_contains(text, ACTION_TERMS), "Describes a concrete corrective action."),
        (_contains(text, VERIFICATION_TERMS), "Includes verification evidence."),
    ]
    return _result(20 + sum(points for (passed, _), points in zip(checks, (20, 15, 30, 15)) if passed), checks)


def score_pa(value: str | None, corrective_action: str | None) -> DeterministicFieldScore:
    text, words, characters = _features(value)
    if not text:
        return _result(0, [(False, "Preventive action documentation is missing.")])
    distinct = text != (corrective_action or "").strip().casefold()
    checks = [
        (words >= 8 and characters >= 40, "Provides preventive detail."),
        (text not in VAGUE, "Uses specific language."),
        (_contains(text, PREVENTION_TERMS), "Defines a recurrence-prevention control."),
        (distinct, "Is distinct from the immediate corrective action."),
    ]
    return _result(20 + sum(points for (passed, _), points in zip(checks, (20, 15, 30, 15)) if passed), checks)


def deterministic_scores(context: IssueAnalysisContext) -> dict[str, DeterministicFieldScore | int]:
    rca = score_rca(context.rca)
    ca = score_ca(context.ca)
    pa = score_pa(context.pa, context.ca)
    overall = round(rca.score * 0.40 + ca.score * 0.30 + pa.score * 0.30)
    return {"rca": rca, "ca": ca, "pa": pa, "overall": overall}
