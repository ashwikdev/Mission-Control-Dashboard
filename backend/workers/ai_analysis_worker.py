"""Claim one AI job, invoke the agent, and persist a validated result."""

from __future__ import annotations

import logging

from agent import analyze_issue
from agent.providers.codex_cli_provider import CodexProviderError

from ..ai_database import get_ai_connection
from ..repositories.ai_analysis_repository import save_completed_result
from ..repositories.issue_analysis_repository import get_issue_analysis_context

logger = logging.getLogger("crd_ai.worker")


def process_once() -> bool:
    with get_ai_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT * FROM analysis_jobs
                WHERE status = 'queued'
                ORDER BY created_at
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """
            )
            job = cursor.fetchone()
            if job is None:
                return False
            cursor.execute(
                "UPDATE analysis_jobs SET status = 'collecting_context', claimed_at = NOW(), attempt_count = attempt_count + 1 WHERE id = %s",
                (job["id"],),
            )
        connection.commit()
    try:
        source = get_issue_analysis_context(job["project_id"], job["task_id"])
        if source is None:
            raise RuntimeError("AI_CONTEXT_INCOMPLETE")
        context, current_hash = source
        if current_hash != job["source_hash"]:
            raise RuntimeError("AI_SOURCE_CHANGED")
        with get_ai_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("UPDATE analysis_jobs SET status = 'generating' WHERE id = %s", (job["id"],))
            connection.commit()
        result = analyze_issue(context)
        with get_ai_connection() as connection:
            save_completed_result(connection, dict(job), context, result)
            connection.commit()
    except Exception as error:
        if str(error) in {"AI_CONTEXT_INCOMPLETE", "AI_SOURCE_CHANGED"}:
            code = str(error)
            error_message = str(error)
        elif isinstance(error, CodexProviderError):
            code = error.code
            error_message = str(error)[:2000]
        else:
            code = "AI_PROVIDER_UNAVAILABLE"
            error_message = "Analysis failed. Check worker logs."
        logger.exception("Analysis job %s failed", job["id"])
        with get_ai_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE analysis_jobs SET status = 'failed', completed_at = NOW(), error_code = %s, error_message = %s WHERE id = %s",
                    (code, error_message, job["id"]),
                )
            connection.commit()
    return True


if __name__ == "__main__":
    raise SystemExit(0 if process_once() else 1)
