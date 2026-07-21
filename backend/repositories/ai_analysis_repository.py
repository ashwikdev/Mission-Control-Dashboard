"""Persistence and read models for AI analysis results."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import psycopg

from agent.config import AgentSettings
from agent.contracts import IssueAnalysisContext, IssueAnalysisResult

from ..ai_database import get_ai_connection
from ..config import AI_ENABLED

ACTIVE_STATES = {"queued", "collecting_context", "scoring", "generating", "validating"}


def delete_project_analysis(project_id: UUID) -> int:
    """Delete a project's AI jobs; dependent results cascade in the AI database."""
    if not AI_ENABLED:
        return 0
    with get_ai_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM analysis_jobs WHERE project_id = %s", (project_id,))
            deleted = cursor.rowcount
        connection.commit()
    return deleted


def empty_summary(status: str = "not_analyzed") -> dict[str, Any]:
    return {"status": status, "overall_score": None, "stale": False, "completed_at": None}


def summaries_for_issues(project_id: UUID, source_hashes: dict[str, str | None]) -> dict[str, dict[str, Any]]:
    if not source_hashes:
        return {}
    defaults = {task_id: empty_summary("not_analyzed") for task_id in source_hashes}
    if not AI_ENABLED:
        return {task_id: empty_summary("disabled") for task_id in source_hashes}
    with get_ai_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT DISTINCT ON (task_id)
                       task_id, status, source_hash, created_at
                FROM analysis_jobs
                WHERE project_id = %s AND task_id = ANY(%s)
                ORDER BY task_id, created_at DESC
                """,
                (project_id, list(source_hashes)),
            )
            jobs = {row["task_id"]: dict(row) for row in cursor.fetchall()}
            cursor.execute(
                """
                SELECT task_id, source_hash, overall_score, completed_at
                FROM latest_issue_analysis
                WHERE project_id = %s AND task_id = ANY(%s)
                """,
                (project_id, list(source_hashes)),
            )
            completed = {row["task_id"]: dict(row) for row in cursor.fetchall()}
    for task_id, current_hash in source_hashes.items():
        result = completed.get(task_id)
        if result:
            defaults[task_id] = {
                "status": "completed",
                "overall_score": result["overall_score"],
                "stale": result["source_hash"] != current_hash,
                "completed_at": result["completed_at"].isoformat() if result["completed_at"] else None,
            }
        elif task_id in jobs:
            defaults[task_id] = empty_summary(jobs[task_id]["status"])
    return defaults


def _field_payload(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "applicable": bool(row["applicable"]),
        "deterministic_score": row["deterministic_score"],
        "score": row["ai_score"],
        "confidence": float(row["confidence"] or 0),
        "rating": row["rating"],
        "summary": row["summary"] or "",
        "strengths": row["strengths"] or [],
        "weaknesses": row["weaknesses"] or [],
        "missing_information": row["missing_information"] or [],
        "suggested_text": row["suggested_text"],
        "technical_validation_status": row["technical_validation_status"],
    }


def latest_result(project_id: UUID, task_id: str, current_hash: str) -> dict[str, Any]:
    if not AI_ENABLED:
        return empty_summary("disabled")
    with get_ai_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM latest_issue_analysis WHERE project_id = %s AND task_id = %s",
                (project_id, task_id),
            )
            latest = cursor.fetchone()
            if latest:
                cursor.execute(
                    "SELECT * FROM field_assessments WHERE run_id = %s ORDER BY field_type",
                    (latest["run_id"],),
                )
                fields = {row["field_type"]: _field_payload(dict(row)) for row in cursor.fetchall()}
                return {
                    "status": "completed",
                    "run_id": str(latest["run_id"]),
                    "source_hash": latest["source_hash"],
                    "stale": latest["source_hash"] != current_hash,
                    "completed_at": latest["completed_at"].isoformat() if latest["completed_at"] else None,
                    "task_summary": latest["task_summary"],
                    "overall_score": latest["overall_score"],
                    "overall_confidence": float(latest["overall_confidence"] or 0),
                    "fields": fields,
                    "cross_field_findings": latest["cross_field_findings"] or [],
                    "recommended_tests": latest["recommended_tests"] or [],
                    "important_limitation": latest["important_limitation"],
                }
            cursor.execute(
                """
                SELECT id, status, created_at, error_code, error_message
                FROM analysis_jobs
                WHERE project_id = %s AND task_id = %s
                ORDER BY created_at DESC LIMIT 1
                """,
                (project_id, task_id),
            )
            job = cursor.fetchone()
    if not job:
        return empty_summary()
    return {**empty_summary(job["status"]), "run_id": str(job["id"]), "error_code": job["error_code"]}


def create_job(project_id: UUID, task_id: str, source_hash: str, trigger_type: str) -> dict[str, Any]:
    with get_ai_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, status, created_at
                FROM analysis_jobs
                WHERE project_id = %s AND task_id = %s AND source_hash = %s
                  AND status = ANY(%s)
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (project_id, task_id, source_hash, list(ACTIVE_STATES)),
            )
            active = cursor.fetchone()
            if active:
                return {
                    "run_id": str(active["id"]),
                    "status": active["status"],
                    "created_at": active["created_at"].isoformat(),
                }
            cursor.execute(
                """
                INSERT INTO analysis_jobs (project_id, task_id, source_hash, trigger_type)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (project_id, task_id, source_hash, trigger_type) DO UPDATE
                    SET created_at = analysis_jobs.created_at
                RETURNING id, status, created_at
                """,
                (project_id, task_id, source_hash, trigger_type),
            )
            row = cursor.fetchone()
        connection.commit()
    return {"run_id": str(row["id"]), "status": row["status"], "created_at": row["created_at"].isoformat()}


def run_status(run_id: UUID) -> dict[str, Any] | None:
    with get_ai_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, project_id, task_id, source_hash, status, created_at, claimed_at, completed_at, error_code FROM analysis_jobs WHERE id = %s",
                (run_id,),
            )
            row = cursor.fetchone()
    if not row:
        return None
    return {key: (value.isoformat() if hasattr(value, "isoformat") else str(value) if isinstance(value, UUID) else value) for key, value in dict(row).items()}


def save_completed_result(
    connection: Any,
    job: dict[str, Any],
    context: IssueAnalysisContext,
    result: IssueAnalysisResult,
) -> UUID:
    settings = AgentSettings()
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO analysis_runs (
                job_id, project_id, task_id, source_hash, status,
                model_provider, model_name, prompt_version, rubric_version,
                context_json, started_at, completed_at
            ) VALUES (%s, %s, %s, %s, 'completed', 'codex_cli', %s, %s, %s, %s::jsonb, NOW(), NOW())
            RETURNING id
            """,
            (
                job["id"], job["project_id"], job["task_id"], job["source_hash"],
                settings.codex_model or "default", settings.prompt_version, settings.rubric_version,
                json.dumps(context.model_dump(), default=str),
            ),
        )
        run_id = cursor.fetchone()["id"]
        source_values = {"rca": context.rca, "ca": context.ca, "pa": context.pa}
        for field_type in ("rca", "ca", "pa"):
            assessment = getattr(result.fields, field_type)
            cursor.execute(
                """
                INSERT INTO field_assessments (
                    run_id, field_type, source_text, applicable, deterministic_score,
                    ai_score, confidence, rating, summary, strengths, weaknesses,
                    missing_information, suggested_text, technical_validation_status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s)
                """,
                (
                    run_id, field_type, source_values[field_type], assessment.applicable,
                    assessment.deterministic_score, assessment.score, assessment.confidence,
                    assessment.rating, assessment.summary, json.dumps(assessment.strengths),
                    json.dumps(assessment.weaknesses), json.dumps(assessment.missing_information),
                    assessment.suggested_text, assessment.technical_validation_status,
                ),
            )
        cursor.execute(
            """
            INSERT INTO analysis_insights (
                run_id, overall_score, overall_confidence, task_summary,
                recommended_tests, cross_field_findings, important_limitation
            ) VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
            """,
            (
                run_id, result.overall_score, result.overall_confidence, result.task_summary,
                json.dumps(result.recommended_tests), json.dumps(result.cross_field_findings),
                result.important_limitation,
            ),
        )
        cursor.execute(
            "UPDATE analysis_jobs SET status = 'completed', completed_at = NOW(), error_code = NULL, error_message = NULL WHERE id = %s",
            (job["id"],),
        )
    return run_id
