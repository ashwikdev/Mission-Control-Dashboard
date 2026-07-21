"""Persistence for discovered ClickUp Lists and field mappings."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import psycopg

from backend.clickup_service import FieldMapping, ListScope


def save_discovery(
    connection: psycopg.Connection[Any],
    project_id: UUID,
    lists: list[ListScope],
    mappings: list[FieldMapping],
    list_results: list[dict[str, Any]],
    warnings: list[str],
) -> None:
    result_by_list = {item["list"].list_id: item for item in list_results}
    list_ids = [location.list_id for location in lists]
    with connection.cursor() as cursor:
        if list_ids:
            cursor.execute(
                "DELETE FROM project_lists WHERE project_id = %s AND NOT (list_id = ANY(%s))",
                (project_id, list_ids),
            )
        else:
            cursor.execute("DELETE FROM project_lists WHERE project_id = %s", (project_id,))

        for location in lists:
            result = result_by_list[location.list_id]
            cursor.execute(
                """
                INSERT INTO project_lists (
                    project_id, list_id, list_name, folder_id, folder_name,
                    space_id, is_supported, mapping_warning, last_verified_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (project_id, list_id) DO UPDATE SET
                    list_name = EXCLUDED.list_name,
                    folder_id = EXCLUDED.folder_id,
                    folder_name = EXCLUDED.folder_name,
                    space_id = EXCLUDED.space_id,
                    is_supported = EXCLUDED.is_supported,
                    mapping_warning = EXCLUDED.mapping_warning,
                    last_verified_at = NOW()
                """,
                (
                    project_id,
                    location.list_id,
                    location.list_name,
                    location.folder_id,
                    location.folder_name,
                    location.space_id,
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
                    uat_option_id, uat_option_name,
                    mapping_status, last_verified_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (project_id, list_id, logical_field_name) DO UPDATE SET
                    clickup_field_id = EXCLUDED.clickup_field_id,
                    clickup_field_name = EXCLUDED.clickup_field_name,
                    field_type = EXCLUDED.field_type,
                    production_option_id = EXCLUDED.production_option_id,
                    production_option_name = EXCLUDED.production_option_name,
                    uat_option_id = EXCLUDED.uat_option_id,
                    uat_option_name = EXCLUDED.uat_option_name,
                    mapping_status = EXCLUDED.mapping_status,
                    last_verified_at = NOW()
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
        cursor.execute(
            "UPDATE projects SET warnings = %s::jsonb, updated_at = NOW() WHERE project_id = %s",
            (json.dumps(warnings), project_id),
        )
    connection.commit()

