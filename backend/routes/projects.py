from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, Response, status

from ..api_models import CreateProjectRequest
from ..clickup_service import ClickUpClient, audit_fields, discover_lists, discover_scope
from ..database import get_connection, transaction
from ..errors import ApiError
from ..response_mappers import iso_or_none, json_list, project_summary
from ..repositories.ai_analysis_repository import delete_project_analysis
from ..route_support import database_error
from ..sync_service import is_running, start_refresh

router = APIRouter(prefix="/api", tags=["projects"])
logger = logging.getLogger("crd_api")

@router.get("/projects")
def list_projects() -> dict[str, Any]:
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT project_id, clickup_id, name, scope_type, status,
                           last_successful_sync_at, last_sync_status, warnings
                    FROM projects
                    WHERE is_active = TRUE
                    ORDER BY name, created_at
                    """
                )
                items = [project_summary(dict(row)) for row in cursor.fetchall()]
        return {"items": items}
    except psycopg.Error as error:
        raise database_error(error) from error


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(request: CreateProjectRequest) -> dict[str, Any]:
    client = ClickUpClient()
    scope = discover_scope(client, request.clickup_id)
    lists = discover_lists(client, scope)
    if not lists:
        raise ApiError(
            "NO_LISTS_FOUND",
            "No active ClickUp Lists were found in this scope.",
            422,
        )
    mappings, list_results, warnings = audit_fields(client, lists)
    supported_count = sum(1 for item in list_results if item["is_supported"])
    if supported_count == 0:
        raise ApiError(
            "REQUIRED_FIELDS_NOT_FOUND",
            "Issue Type - Web with Production and UAT options was not resolved in any List.",
            422,
            {"lists_total": len(lists)},
        )

    project_id = uuid4()
    project_status = "initial_sync"
    try:
        with transaction() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT project_id
                    FROM projects
                    WHERE clickup_id = %s AND scope_type = %s AND is_active = TRUE
                    """,
                    (scope.clickup_id, scope.scope_type),
                )
                duplicate = cursor.fetchone()
                if duplicate:
                    raise ApiError(
                        "PROJECT_ALREADY_EXISTS",
                        "This ClickUp project has already been added.",
                        409,
                        {"project_id": str(duplicate["project_id"])},
                    )

                cursor.execute(
                    """
                    INSERT INTO projects (
                        project_id, clickup_id, scope_type, name,
                        workspace_id, workspace_name, space_id, space_name,
                        folder_id, folder_name, list_id, list_name,
                        status, warnings
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s::jsonb
                    )
                    """,
                    (
                        project_id,
                        scope.clickup_id,
                        scope.scope_type,
                        scope.name,
                        scope.workspace_id,
                        scope.workspace_name,
                        scope.space_id,
                        scope.space_name,
                        scope.folder_id,
                        scope.folder_name,
                        scope.list_id,
                        scope.list_name,
                        project_status,
                        json.dumps(warnings),
                    ),
                )

                result_by_list = {item["list"].list_id: item for item in list_results}
                for location in lists:
                    result = result_by_list[location.list_id]
                    cursor.execute(
                        """
                        INSERT INTO project_lists (
                            project_id, list_id, list_name, folder_id, folder_name,
                            space_id, is_supported, mapping_warning
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            project_id,
                            location.list_id,
                            location.list_name,
                            location.folder_id,
                            location.folder_name,
                            location.space_id or scope.space_id,
                            result["is_supported"],
                            result["mapping_warning"],
                        ),
                    )

                for mapping in mappings:
                    cursor.execute(
                        """
                        INSERT INTO project_field_mappings (
                            project_id, list_id, logical_field_name,
                            clickup_field_id, clickup_field_name, field_type,
                            production_option_id, production_option_name,
                            uat_option_id, uat_option_name, mapping_status
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            project_id,
                            mapping.list_id,
                            mapping.logical_field_name,
                            mapping.clickup_field_id,
                            mapping.clickup_field_name,
                            mapping.field_type,
                            mapping.production_option_id,
                            mapping.production_option_name,
                            mapping.uat_option_id,
                            mapping.uat_option_name,
                            mapping.mapping_status,
                        ),
                    )
    except ApiError:
        raise
    except psycopg.Error as error:
        raise database_error(error) from error

    try:
        sync = start_refresh(project_id)
    except ApiError as error:
        logger.warning("Project was created but initial sync could not start: %s", error)
        with transaction() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE projects
                    SET status = 'warning', last_sync_status = 'failed',
                        last_sync_error = %s, updated_at = NOW()
                    WHERE project_id = %s
                    """,
                    (error.message, project_id),
                )
        sync = {"state": "failed", "error": error.message}

    return {
        "project": {
            "project_id": str(project_id),
            "clickup_id": scope.clickup_id,
            "name": scope.name,
            "scope_type": scope.scope_type,
            "status": project_status,
            "warnings": warnings,
        },
        "sync": sync,
    }


@router.get("/projects/{project_id}")
def get_project(project_id: UUID) -> dict[str, Any]:
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM projects WHERE project_id = %s AND is_active = TRUE",
                    (project_id,),
                )
                project = cursor.fetchone()
                if not project:
                    raise ApiError("PROJECT_NOT_FOUND", "Project not found.", 404)
                cursor.execute(
                    """
                    SELECT
                        COUNT(*) AS lists_total,
                        COUNT(*) FILTER (WHERE is_supported = TRUE) AS lists_supported,
                        COUNT(*) FILTER (
                            WHERE is_supported = TRUE AND mapping_warning IS NOT NULL
                        ) AS lists_partial
                    FROM project_lists
                    WHERE project_id = %s
                    """,
                    (project_id,),
                )
                coverage = cursor.fetchone() or {}
        return {
            "project_id": str(project["project_id"]),
            "clickup_id": project["clickup_id"],
            "name": project["name"],
            "scope_type": project["scope_type"],
            "status": project["status"],
            "scope": {
                "workspace_id": project["workspace_id"],
                "workspace_name": project["workspace_name"],
                "space_id": project["space_id"],
                "space_name": project["space_name"],
                "folder_id": project["folder_id"],
                "folder_name": project["folder_name"],
                "list_id": project["list_id"],
                "list_name": project["list_name"],
            },
            "field_coverage": {
                "lists_total": int(coverage.get("lists_total") or 0),
                "lists_supported": int(coverage.get("lists_supported") or 0),
                "lists_partial": int(coverage.get("lists_partial") or 0),
            },
            "warnings": json_list(project["warnings"]),
            "last_successful_sync_at": iso_or_none(project["last_successful_sync_at"]),
            "last_sync_status": project["last_sync_status"],
        }
    except ApiError:
        raise
    except psycopg.Error as error:
        raise database_error(error) from error


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: UUID) -> Response:
    if is_running(str(project_id)):
        raise ApiError(
            "PROJECT_DELETE_BLOCKED",
            "The project cannot be deleted while synchronization is running.",
            409,
        )
    try:
        with transaction() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT project_id FROM projects WHERE project_id = %s AND is_active = TRUE FOR UPDATE",
                    (project_id,),
                )
                if cursor.fetchone() is None:
                    raise ApiError("PROJECT_NOT_FOUND", "Project not found.", 404)
                try:
                    delete_project_analysis(project_id)
                except psycopg.Error as error:
                    raise ApiError(
                        "AI_DATABASE_UNAVAILABLE",
                        "The project was not deleted because its AI analysis data could not be removed.",
                        503,
                    ) from error
                cursor.execute(
                    "DELETE FROM projects WHERE project_id = %s AND is_active = TRUE",
                    (project_id,),
                )
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except ApiError:
        raise
    except psycopg.Error as error:
        raise database_error(error) from error


