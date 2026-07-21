"""Transfer source-database outbox events into idempotent AI jobs."""

from __future__ import annotations

import logging

from ..database import get_connection
from ..repositories.ai_analysis_repository import create_job

logger = logging.getLogger("crd_ai.dispatcher")


def dispatch_once() -> bool:
    with get_connection() as source:
        with source.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, project_id, task_id, source_hash
                FROM analysis_outbox
                WHERE status IN ('pending', 'failed') AND attempt_count < 5
                ORDER BY created_at
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """
            )
            event = cursor.fetchone()
            if event is None:
                return False
            cursor.execute(
                "UPDATE analysis_outbox SET status = 'claimed', claimed_at = NOW(), attempt_count = attempt_count + 1 WHERE id = %s",
                (event["id"],),
            )
        source.commit()
    try:
        create_job(event["project_id"], event["task_id"], event["source_hash"], "source_change")
    except Exception as error:
        logger.exception("Could not dispatch analysis event %s", event["id"])
        with get_connection() as source:
            with source.cursor() as cursor:
                cursor.execute(
                    "UPDATE analysis_outbox SET status = 'failed', error_message = %s WHERE id = %s",
                    (str(error)[:1000], event["id"]),
                )
            source.commit()
        return True
    with get_connection() as source:
        with source.cursor() as cursor:
            cursor.execute(
                "UPDATE analysis_outbox SET status = 'completed', completed_at = NOW(), error_message = NULL WHERE id = %s",
                (event["id"],),
            )
        source.commit()
    return True


if __name__ == "__main__":
    raise SystemExit(0 if dispatch_once() else 1)
