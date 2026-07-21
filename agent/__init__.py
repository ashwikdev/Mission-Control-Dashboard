"""Database-independent defect documentation analysis."""

from .analyze_issue import analyze_issue
from .contracts import IssueAnalysisContext, IssueAnalysisResult

__all__ = ["IssueAnalysisContext", "IssueAnalysisResult", "analyze_issue"]
