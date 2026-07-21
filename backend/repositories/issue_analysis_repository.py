"""Read normalized analysis context from the CRD source database."""

from __future__ import annotations

from uuid import UUID

from agent.contracts import IssueAnalysisContext, IssueLocationContext

from ..database import get_connection


def get_issue_analysis_context(project_id: UUID, task_id: str) -> tuple[IssueAnalysisContext, str] | None:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT i.project_id, i.task_id, i.custom_id, i.title,
                       COALESCE(i.markdown_description, i.description, '') AS description,
                       i.environment, i.raw_status, i.priority,
                       i.rca_text, i.ca_text, i.pa_text, i.ai_source_hash,
                       il.folder_name, il.list_name
                FROM issues AS i
                LEFT JOIN LATERAL (
                    SELECT folder_name, list_name
                    FROM issue_locations
                    WHERE project_id = i.project_id AND task_id = i.task_id
                    ORDER BY is_home_location DESC, list_name
                    LIMIT 1
                ) AS il ON TRUE
                WHERE i.project_id = %s AND i.task_id = %s AND i.is_reportable = TRUE
                LIMIT 1
                """,
                (project_id, task_id),
            )
            row = cursor.fetchone()
    if row is None or not row.get("ai_source_hash"):
        return None
    context = IssueAnalysisContext(
        project_id=str(row["project_id"]),
        task_id=row["task_id"],
        custom_id=row["custom_id"],
        title=row["title"] or "Untitled issue",
        description=row["description"],
        environment=row["environment"],
        status=row["raw_status"],
        priority=row["priority"],
        rca=row["rca_text"],
        ca=row["ca_text"],
        pa=row["pa_text"],
        location=IssueLocationContext(folder=row["folder_name"], list=row["list_name"]),
    )
    return context, row["ai_source_hash"]
