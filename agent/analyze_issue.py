"""Public analysis entry point."""

from __future__ import annotations

from .config import AgentSettings
from .contracts import IssueAnalysisContext, IssueAnalysisResult
from .providers.codex_cli_provider import analyze_with_codex
from .scoring.quality_scoring import deterministic_scores


def analyze_issue(context: IssueAnalysisContext) -> IssueAnalysisResult:
    return analyze_with_codex(context, deterministic_scores(context), AgentSettings())
