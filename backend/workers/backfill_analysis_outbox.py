"""Queue legacy source issues that existed before AI source hashes were added."""

from __future__ import annotations

from etl.normalization import ai_source_hash

from ..database import get_connection


def backfill() -> int:
    """Hash and enqueue every reportable issue missing an AI source hash."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT project_id, task_id, title, description,
                       markdown_description, environment, raw_status, priority,
                       rca_text, ca_text, pa_text
                FROM issues
                WHERE is_reportable = TRUE AND ai_source_hash IS NULL
                ORDER BY project_id, task_id
                FOR UPDATE
                """
            )
            issues = cursor.fetchall()
            for issue in issues:
                source_hash = ai_source_hash(issue)
                cursor.execute(
                    """
                    UPDATE issues
                    SET ai_source_hash = %s
                    WHERE project_id = %s AND task_id = %s
                    """,
                    (source_hash, issue["project_id"], issue["task_id"]),
                )
                cursor.execute(
                    """
                    INSERT INTO analysis_outbox (project_id, task_id, source_hash)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (project_id, task_id, source_hash, event_type)
                    DO NOTHING
                    """,
                    (issue["project_id"], issue["task_id"], source_hash),
                )
        connection.commit()
    return len(issues)


if __name__ == "__main__":
    print(f"queued {backfill()} legacy issues")
