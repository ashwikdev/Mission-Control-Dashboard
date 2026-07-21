import pytest
from pydantic import ValidationError

from agent.contracts import FieldAssessment, IssueAnalysisContext
from agent.providers.codex_cli_provider import _resolve_executable
from agent.scoring.quality_scoring import deterministic_scores, score_pa, score_rca
from backend.repositories.ai_analysis_repository import empty_summary
from etl.issue_store import upsert_issue


def context(**changes):
    values = {
        "project_id": "11111111-1111-1111-1111-111111111111",
        "task_id": "task-1",
        "title": "Wrong school displayed",
        "description": "The generated PDF displays the wrong school.",
    }
    values.update(changes)
    return IssueAnalysisContext(**values)


def test_missing_documentation_scores_zero():
    scores = deterministic_scores(context())
    assert scores["rca"].score == 0
    assert scores["ca"].score == 0
    assert scores["pa"].score == 0
    assert scores["overall"] == 0


def test_detailed_rca_scores_above_vague_rca():
    vague = score_rca("Code issue")
    detailed = score_rca(
        "The PDF generation service used a hardcoded school value because the branch mapping was not loaded before rendering."
    )
    assert detailed.score > vague.score


def test_preventive_action_is_penalized_when_copied_from_corrective_action():
    value = "Added validation to the branch mapping and verified the current PDF output."
    copied = score_pa(value, value)
    distinct = score_pa(
        "Added an automated regression test and monitoring guard to prevent an invalid branch mapping from recurring.",
        value,
    )
    assert distinct.score > copied.score


def test_contract_rejects_invalid_score():
    with pytest.raises(ValidationError):
        FieldAssessment(
            applicable=True,
            deterministic_score=50,
            score=101,
            confidence=0.8,
            rating="good",
            summary="Summary",
            strengths=[],
            weaknesses=[],
            missing_information=[],
            suggested_text=None,
            technical_validation_status="not_performed",
        )


def test_not_analyzed_summary_keeps_score_absent():
    assert empty_summary() == {
        "status": "not_analyzed",
        "overall_score": None,
        "stale": False,
        "completed_at": None,
    }


def test_project_analysis_delete_uses_cascade_root(monkeypatch):
    from backend.repositories import ai_analysis_repository as repository

    class Cursor:
        rowcount = 3

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def execute(self, statement, params):
            assert statement == "DELETE FROM analysis_jobs WHERE project_id = %s"
            assert params == ("project-1",)

    class Connection:
        committed = False

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def cursor(self):
            return Cursor()

        def commit(self):
            self.committed = True

    connection = Connection()
    monkeypatch.setattr(repository, "AI_ENABLED", True)
    monkeypatch.setattr(repository, "get_ai_connection", lambda: connection)

    assert repository.delete_project_analysis("project-1") == 3
    assert connection.committed is True


def test_codex_resolver_accepts_an_explicit_executable(tmp_path):
    executable = tmp_path / "codex"
    executable.write_text("#!/bin/sh\n", encoding="utf-8")
    executable.chmod(0o700)
    assert _resolve_executable(str(executable)) == str(executable)


class FakeCursor:
    def __init__(self, existing):
        self.existing = existing
        self.statements = []

    def execute(self, statement, params=None):
        self.statements.append((statement, params))

    def fetchone(self):
        return self.existing


def test_issue_upsert_does_not_automatically_enqueue_ai_analysis():
    project = {"project_id": "11111111-1111-1111-1111-111111111111", "space_id": "space-1"}
    record = {
        "task_id": "task-1",
        "record_hash": "record-hash",
        "ai_source_hash": "new-ai-hash",
        "assignees": [],
        "tags": [],
        "raw_task_json": {},
    }
    changed = FakeCursor({"record_hash": "old-record", "ai_source_hash": "old-ai-hash"})
    upsert_issue(changed, project, record, None)
    assert not any("INSERT INTO analysis_outbox" in statement for statement, _ in changed.statements)

    unchanged = FakeCursor({"record_hash": "record-hash", "ai_source_hash": "new-ai-hash"})
    upsert_issue(unchanged, project, record, None)
    assert not any("INSERT INTO analysis_outbox" in statement for statement, _ in unchanged.statements)
