from __future__ import annotations

import logging
from uuid import UUID

import psycopg

from .database import get_connection
from .errors import ApiError

logger = logging.getLogger("crd_api")


def database_error(error: Exception) -> ApiError:
    logger.exception("Database operation failed", exc_info=error)
    return ApiError(
        "DATABASE_UNAVAILABLE",
        "The database operation could not be completed.",
        503,
    )


def resolve_project_id(explicit_project_id: UUID | None) -> UUID:
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                if explicit_project_id:
                    cursor.execute(
                        """
                        SELECT project_id
                        FROM projects
                        WHERE project_id = %s AND is_active = TRUE
                        """,
                        (explicit_project_id,),
                    )
                    if cursor.fetchone() is None:
                        raise ApiError("PROJECT_NOT_FOUND", "Project not found.", 404)
                    return explicit_project_id

                cursor.execute(
                    "SELECT project_id FROM projects "
                    "WHERE is_active = TRUE ORDER BY created_at"
                )
                rows = cursor.fetchall()
    except ApiError:
        raise
    except psycopg.Error as error:
        raise database_error(error) from error

    if not rows:
        raise ApiError(
            "PROJECT_NOT_FOUND", "No active projects have been added.", 404
        )
    if len(rows) > 1:
        raise ApiError(
            "INVALID_FILTER_VALUE",
            "project_id is required when more than one project is active.",
            422,
        )
    return rows[0]["project_id"]
