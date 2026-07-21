from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import requests

from .config import (
    CLICKUP_MAX_RETRIES,
    CLICKUP_REQUEST_TIMEOUT_SECONDS,
    CLICKUP_TOKEN,
    KNOWN_FIELD_IDS,
    KNOWN_FIELD_NAMES,
    PRODUCTION_OPTION_ID,
    PRODUCTION_OPTION_NAME,
    UAT_OPTION_ID,
    UAT_OPTION_NAME,
)
from .errors import ApiError

BASE_URL = "https://api.clickup.com/api/v2"


def normalize(value: Any) -> str:
    return "" if value is None else str(value).strip().casefold()


@dataclass(frozen=True)
class Scope:
    scope_type: str
    clickup_id: str
    name: str
    workspace_id: str | None
    workspace_name: str | None
    space_id: str | None
    space_name: str | None
    folder_id: str | None
    folder_name: str | None
    list_id: str | None
    list_name: str | None


@dataclass(frozen=True)
class ListScope:
    list_id: str
    list_name: str
    folder_id: str | None
    folder_name: str | None
    space_id: str | None


@dataclass(frozen=True)
class FieldMapping:
    list_id: str
    logical_field_name: str
    clickup_field_id: str | None
    clickup_field_name: str | None
    field_type: str | None
    production_option_id: str | None
    production_option_name: str | None
    uat_option_id: str | None
    uat_option_name: str | None
    mapping_status: str


class ClickUpHTTPError(ApiError):
    def __init__(self, status_code: int, message: str) -> None:
        if status_code in {401, 403}:
            code = "CLICKUP_ACCESS_DENIED"
            public_message = "The configured ClickUp connection cannot access this object."
            public_status = 403
        elif status_code == 404:
            code = "CLICKUP_ITEM_NOT_FOUND"
            public_message = "The requested ClickUp object was not found."
            public_status = 404
        else:
            code = "CLICKUP_UNAVAILABLE"
            public_message = "ClickUp rejected the request."
            public_status = 502
        super().__init__(code, public_message, public_status)
        self.status_code = status_code
        self.internal_message = message


class ClickUpClient:
    def __init__(self, token: str = CLICKUP_TOKEN) -> None:
        if not token:
            raise ApiError(
                "CLICKUP_ACCESS_DENIED",
                "The backend ClickUp token is not configured.",
                503,
            )
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": token,
                "Accept": "application/json",
                "User-Agent": "crd-control-center/4.0",
            }
        )

    def get_json(
        self,
        endpoint: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{BASE_URL}{endpoint}"
        for attempt in range(CLICKUP_MAX_RETRIES):
            try:
                response = self.session.get(
                    url,
                    params=params,
                    timeout=CLICKUP_REQUEST_TIMEOUT_SECONDS,
                )
            except requests.RequestException as error:
                if attempt == CLICKUP_MAX_RETRIES - 1:
                    raise ApiError(
                        "CLICKUP_UNAVAILABLE",
                        "ClickUp could not be reached.",
                        502,
                    ) from error
                time.sleep(2**attempt)
                continue

            if response.status_code == 429:
                if attempt == CLICKUP_MAX_RETRIES - 1:
                    raise ApiError(
                        "CLICKUP_UNAVAILABLE",
                        "ClickUp rate-limited the request.",
                        502,
                    )
                try:
                    delay = max(float(response.headers.get("Retry-After", "1")), 1.0)
                except ValueError:
                    delay = float(2**attempt)
                time.sleep(delay)
                continue

            if 500 <= response.status_code < 600:
                if attempt == CLICKUP_MAX_RETRIES - 1:
                    raise ApiError(
                        "CLICKUP_UNAVAILABLE",
                        "ClickUp is temporarily unavailable.",
                        502,
                    )
                time.sleep(2**attempt)
                continue

            if not response.ok:
                raise ClickUpHTTPError(response.status_code, response.text[:1000])

            try:
                payload = response.json()
            except ValueError as error:
                raise ApiError(
                    "CLICKUP_UNAVAILABLE",
                    "ClickUp returned an invalid response.",
                    502,
                ) from error
            if not isinstance(payload, dict):
                raise ApiError(
                    "CLICKUP_UNAVAILABLE",
                    "ClickUp returned an unexpected response.",
                    502,
                )
            return payload

        raise ApiError("CLICKUP_UNAVAILABLE", "ClickUp request failed.", 502)


def _safe_lookup(client: ClickUpClient, endpoint: str) -> tuple[dict[str, Any] | None, int | None]:
    try:
        return client.get_json(endpoint), None
    except ClickUpHTTPError as error:
        return None, error.status_code


def discover_scope(client: ClickUpClient, clickup_id: str) -> Scope:
    statuses: list[int] = []

    space, status = _safe_lookup(client, f"/space/{clickup_id}")
    if space:
        workspace_id = str(space.get("team_id") or space.get("workspace_id") or "") or None
        return Scope(
            scope_type="space",
            clickup_id=clickup_id,
            name=str(space.get("name") or f"Space {clickup_id}"),
            workspace_id=workspace_id,
            workspace_name=None,
            space_id=clickup_id,
            space_name=str(space.get("name") or f"Space {clickup_id}"),
            folder_id=None,
            folder_name=None,
            list_id=None,
            list_name=None,
        )
    if status:
        statuses.append(status)

    folder, status = _safe_lookup(client, f"/folder/{clickup_id}")
    if folder:
        space = folder.get("space") if isinstance(folder.get("space"), dict) else {}
        space_id = str(space.get("id") or "") or None
        return Scope(
            scope_type="folder",
            clickup_id=clickup_id,
            name=str(folder.get("name") or f"Folder {clickup_id}"),
            workspace_id=str(folder.get("team_id") or "") or None,
            workspace_name=None,
            space_id=space_id,
            space_name=space.get("name"),
            folder_id=clickup_id,
            folder_name=str(folder.get("name") or f"Folder {clickup_id}"),
            list_id=None,
            list_name=None,
        )
    if status:
        statuses.append(status)

    clickup_list, status = _safe_lookup(client, f"/list/{clickup_id}")
    if clickup_list:
        space = (
            clickup_list.get("space")
            if isinstance(clickup_list.get("space"), dict)
            else {}
        )
        folder = (
            clickup_list.get("folder")
            if isinstance(clickup_list.get("folder"), dict)
            else {}
        )
        return Scope(
            scope_type="list",
            clickup_id=clickup_id,
            name=str(clickup_list.get("name") or f"List {clickup_id}"),
            workspace_id=str(clickup_list.get("team_id") or "") or None,
            workspace_name=None,
            space_id=str(space.get("id") or "") or None,
            space_name=space.get("name"),
            folder_id=str(folder.get("id") or "") or None,
            folder_name=folder.get("name"),
            list_id=clickup_id,
            list_name=str(clickup_list.get("name") or f"List {clickup_id}"),
        )
    if status:
        statuses.append(status)

    if any(code in {401, 403} for code in statuses):
        raise ApiError(
            "CLICKUP_ACCESS_DENIED",
            "The configured ClickUp connection cannot access this ID.",
            403,
            {"clickup_id": clickup_id},
        )
    raise ApiError(
        "CLICKUP_ITEM_NOT_FOUND",
        "No accessible ClickUp Space, Folder, or List was found for this ID.",
        404,
        {"clickup_id": clickup_id},
    )


def _list_from_payload(item: dict[str, Any], *, folder: dict[str, Any] | None = None) -> ListScope:
    item_folder = folder or (
        item.get("folder") if isinstance(item.get("folder"), dict) else {}
    )
    space = item.get("space") if isinstance(item.get("space"), dict) else {}
    return ListScope(
        list_id=str(item.get("id")),
        list_name=str(item.get("name") or "Unnamed List"),
        folder_id=str(item_folder.get("id") or "") or None,
        folder_name=item_folder.get("name"),
        space_id=str(space.get("id") or "") or None,
    )


def discover_lists(client: ClickUpClient, scope: Scope) -> list[ListScope]:
    unique: dict[str, ListScope] = {}

    if scope.scope_type == "list":
        payload = client.get_json(f"/list/{scope.clickup_id}")
        location = _list_from_payload(payload)
        return [location]

    if scope.scope_type == "folder":
        payload = client.get_json(
            f"/folder/{scope.clickup_id}/list",
            params={"archived": "false"},
        )
        for item in payload.get("lists", []):
            if not isinstance(item, dict) or not item.get("id"):
                continue
            unique[str(item["id"])] = ListScope(
                list_id=str(item["id"]),
                list_name=str(item.get("name") or "Unnamed List"),
                folder_id=scope.folder_id,
                folder_name=scope.folder_name,
                space_id=scope.space_id,
            )
        return sorted(unique.values(), key=lambda item: normalize(item.list_name))

    root = client.get_json(
        f"/space/{scope.clickup_id}/list",
        params={"archived": "false"},
    )
    for item in root.get("lists", []):
        if not isinstance(item, dict) or not item.get("id"):
            continue
        unique[str(item["id"])] = ListScope(
            list_id=str(item["id"]),
            list_name=str(item.get("name") or "Unnamed List"),
            folder_id=None,
            folder_name=None,
            space_id=scope.space_id,
        )

    folders = client.get_json(
        f"/space/{scope.clickup_id}/folder",
        params={"archived": "false"},
    )
    for folder in folders.get("folders", []):
        if not isinstance(folder, dict) or not folder.get("id"):
            continue
        folder_id = str(folder["id"])
        folder_name = str(folder.get("name") or "Unnamed Folder")
        folder_lists = folder.get("lists")
        if not isinstance(folder_lists, list) or not folder_lists:
            folder_lists = client.get_json(
                f"/folder/{folder_id}/list",
                params={"archived": "false"},
            ).get("lists", [])
        for item in folder_lists:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            unique[str(item["id"])] = ListScope(
                list_id=str(item["id"]),
                list_name=str(item.get("name") or "Unnamed List"),
                folder_id=folder_id,
                folder_name=folder_name,
                space_id=scope.space_id,
            )

    return sorted(
        unique.values(),
        key=lambda item: (
            normalize(item.folder_name),
            normalize(item.list_name),
            item.list_id,
        ),
    )


def _field_options(field: dict[str, Any]) -> list[dict[str, Any]]:
    options = field.get("type_config", {}).get("options", [])
    return [option for option in options if isinstance(option, dict)]


def _select_field(fields: list[dict[str, Any]], logical_name: str) -> tuple[dict[str, Any] | None, str]:
    known_id = KNOWN_FIELD_IDS[logical_name]
    known_name = normalize(KNOWN_FIELD_NAMES[logical_name])

    id_matches = [field for field in fields if str(field.get("id") or "") == known_id]
    if len(id_matches) == 1:
        return id_matches[0], "resolved"

    name_matches = [field for field in fields if normalize(field.get("name")) == known_name]
    if len(name_matches) == 1:
        return name_matches[0], "resolved"
    if len(name_matches) > 1:
        return None, "ambiguous"
    return None, "missing"


def _resolve_option(
    options: list[dict[str, Any]],
    known_id: str,
    known_name: str,
) -> tuple[str | None, str | None, bool]:
    for option in options:
        if str(option.get("id") or "") == known_id:
            return known_id, str(option.get("name") or known_name), True
    matches = [option for option in options if normalize(option.get("name")) == normalize(known_name)]
    if len(matches) == 1:
        return str(matches[0].get("id") or "") or None, str(matches[0].get("name") or known_name), True
    return None, None, False


def audit_fields(
    client: ClickUpClient,
    lists: list[ListScope],
) -> tuple[list[FieldMapping], list[dict[str, Any]], list[str]]:
    mappings: list[FieldMapping] = []
    list_results: list[dict[str, Any]] = []
    warnings: list[str] = []

    for location in lists:
        payload = client.get_json(f"/list/{location.list_id}/field")
        fields = [field for field in payload.get("fields", []) if isinstance(field, dict)]
        per_list: dict[str, str] = {}

        for logical_name in ("issue_type", "rca", "ca", "pa"):
            field, status = _select_field(fields, logical_name)
            prod_id = prod_name = uat_id = uat_name = None
            if logical_name == "issue_type" and field is not None:
                options = _field_options(field)
                prod_id, prod_name, prod_ok = _resolve_option(
                    options,
                    PRODUCTION_OPTION_ID,
                    PRODUCTION_OPTION_NAME,
                )
                uat_id, uat_name, uat_ok = _resolve_option(
                    options,
                    UAT_OPTION_ID,
                    UAT_OPTION_NAME,
                )
                if not (prod_ok and uat_ok):
                    status = "missing"

            mappings.append(
                FieldMapping(
                    list_id=location.list_id,
                    logical_field_name=logical_name,
                    clickup_field_id=(str(field.get("id")) if field else None),
                    clickup_field_name=(str(field.get("name")) if field else None),
                    field_type=(str(field.get("type")) if field else None),
                    production_option_id=prod_id,
                    production_option_name=prod_name,
                    uat_option_id=uat_id,
                    uat_option_name=uat_name,
                    mapping_status=status,
                )
            )
            per_list[logical_name] = status

        supported = per_list.get("issue_type") == "resolved"
        missing_actions = [
            name.upper()
            for name in ("rca", "ca", "pa")
            if per_list.get(name) != "resolved"
        ]
        warning = None
        if not supported:
            warning = "Issue Type - Web or its Prod/UAT options were not resolved."
        elif missing_actions:
            warning = f"Missing action fields: {', '.join(missing_actions)}"
        if warning:
            warnings.append(f"{location.list_name}: {warning}")

        list_results.append(
            {
                "list": location,
                "is_supported": supported,
                "mapping_warning": warning,
            }
        )

    return mappings, list_results, warnings
