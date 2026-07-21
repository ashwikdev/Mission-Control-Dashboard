from __future__ import annotations

import time
from typing import Any

import requests


class ClickUpAPIError(RuntimeError):
    """Raised when a ClickUp API operation fails."""


class ClickUpClient:
    BASE_URL = "https://api.clickup.com/api/v2"

    def __init__(
        self,
        api_token: str,
        timeout: int = 30,
    ) -> None:
        cleaned_token = api_token.strip()

        if not cleaned_token:
            raise ValueError(
                "ClickUp API token is required."
            )

        if timeout <= 0:
            raise ValueError(
                "Timeout must be greater than zero."
            )

        self.timeout = timeout

        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": cleaned_token,
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
        )

    def request(
        self,
        method: str,
        endpoint: str,
        *,
        params: dict[str, Any] | None = None,
        max_retries: int = 3,
    ) -> dict[str, Any]:
        if not endpoint.startswith("/"):
            raise ValueError(
                "ClickUp endpoint must start with '/'."
            )

        if max_retries <= 0:
            raise ValueError(
                "max_retries must be greater than zero."
            )

        url = f"{self.BASE_URL}{endpoint}"

        for attempt in range(max_retries):
            try:
                response = self.session.request(
                    method=method,
                    url=url,
                    params=params,
                    timeout=self.timeout,
                )

            except requests.Timeout as exc:
                if attempt == max_retries - 1:
                    raise ClickUpAPIError(
                        "The ClickUp request timed out after "
                        f"{self.timeout} seconds."
                    ) from exc

                time.sleep(2**attempt)
                continue

            except requests.RequestException as exc:
                if attempt == max_retries - 1:
                    raise ClickUpAPIError(
                        "Could not connect to ClickUp: "
                        f"{exc}"
                    ) from exc

                time.sleep(2**attempt)
                continue

            if response.status_code == 429:
                if attempt == max_retries - 1:
                    raise ClickUpAPIError(
                        "The ClickUp API rate limit was exceeded."
                    )

                retry_after = response.headers.get(
                    "Retry-After"
                )

                try:
                    delay = int(
                        retry_after or 2**attempt
                    )
                except ValueError:
                    delay = 2**attempt

                time.sleep(delay)
                continue

            if not response.ok:
                raise ClickUpAPIError(
                    "ClickUp API request failed.\n"
                    f"Status: {response.status_code}\n"
                    f"Endpoint: {endpoint}\n"
                    f"Response: {response.text}"
                )

            try:
                payload = response.json()
            except ValueError as exc:
                raise ClickUpAPIError(
                    "ClickUp returned invalid JSON for "
                    f"endpoint {endpoint}."
                ) from exc

            if not isinstance(payload, dict):
                raise ClickUpAPIError(
                    "ClickUp returned an unexpected response "
                    f"for endpoint {endpoint}."
                )

            return payload

        raise ClickUpAPIError(
            "ClickUp request failed after all retries."
        )

    @staticmethod
    def _get_list_from_response(
        data: dict[str, Any],
        key: str,
        endpoint_name: str,
    ) -> list[dict[str, Any]]:
        value = data.get(key, [])

        if not isinstance(value, list):
            raise ClickUpAPIError(
                f"ClickUp returned an invalid {endpoint_name} response."
            )

        valid_items: list[dict[str, Any]] = []

        for item in value:
            if isinstance(item, dict):
                valid_items.append(item)

        return valid_items

    @staticmethod
    def _deduplicate_tasks(
        tasks: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        unique_tasks: dict[str, dict[str, Any]] = {}
        tasks_without_ids: list[dict[str, Any]] = []

        for task in tasks:
            task_id = str(
                task.get("id") or ""
            ).strip()

            if not task_id:
                tasks_without_ids.append(task)
                continue

            unique_tasks[task_id] = task

        return [
            *unique_tasks.values(),
            *tasks_without_ids,
        ]

    def get_workspaces(
        self,
    ) -> list[dict[str, Any]]:
        data = self.request(
            "GET",
            "/team",
        )

        return self._get_list_from_response(
            data,
            "teams",
            "workspaces",
        )

    def get_spaces(
        self,
        workspace_id: str,
        *,
        include_archived: bool = False,
    ) -> list[dict[str, Any]]:
        data = self.request(
            "GET",
            f"/team/{workspace_id}/space",
            params={
                "archived": str(
                    include_archived
                ).lower(),
            },
        )

        return self._get_list_from_response(
            data,
            "spaces",
            "spaces",
        )

    def get_folders(
        self,
        space_id: str,
        *,
        include_archived: bool = False,
    ) -> list[dict[str, Any]]:
        data = self.request(
            "GET",
            f"/space/{space_id}/folder",
            params={
                "archived": str(
                    include_archived
                ).lower(),
            },
        )

        return self._get_list_from_response(
            data,
            "folders",
            "folders",
        )

    def get_folder_lists(
        self,
        folder_id: str,
        *,
        include_archived: bool = False,
    ) -> list[dict[str, Any]]:
        data = self.request(
            "GET",
            f"/folder/{folder_id}/list",
            params={
                "archived": str(
                    include_archived
                ).lower(),
            },
        )

        return self._get_list_from_response(
            data,
            "lists",
            "folder Lists",
        )

    def get_folderless_lists(
        self,
        space_id: str,
        *,
        include_archived: bool = False,
    ) -> list[dict[str, Any]]:
        data = self.request(
            "GET",
            f"/space/{space_id}/list",
            params={
                "archived": str(
                    include_archived
                ).lower(),
            },
        )

        return self._get_list_from_response(
            data,
            "lists",
            "folderless Lists",
        )

    def _get_task_pages(
        self,
        list_id: str,
        *,
        archived: bool,
        include_closed: bool,
        include_subtasks: bool,
        include_tasks_in_multiple_lists: bool,
    ) -> list[dict[str, Any]]:
        all_tasks: list[dict[str, Any]] = []
        page = 0
        maximum_pages = 1000

        while page < maximum_pages:
            data = self.request(
                "GET",
                f"/list/{list_id}/task",
                params={
                    "page": page,
                    "archived": str(
                        archived
                    ).lower(),
                    "include_closed": str(
                        include_closed
                    ).lower(),
                    "subtasks": str(
                        include_subtasks
                    ).lower(),
                    "include_timl": str(
                        include_tasks_in_multiple_lists
                    ).lower(),
                    "include_markdown_description": "true",
                },
            )

            current_page = self._get_list_from_response(
                data,
                "tasks",
                "tasks",
            )

            if not current_page:
                break

            all_tasks.extend(current_page)

            if len(current_page) < 100:
                break

            page += 1

        else:
            raise ClickUpAPIError(
                "ClickUp task pagination exceeded "
                f"{maximum_pages} pages for List {list_id}."
            )

        return all_tasks

    def get_tasks(
        self,
        list_id: str,
        *,
        include_closed: bool = True,
        include_subtasks: bool = False,
        include_archived: bool = False,
        include_tasks_in_multiple_lists: bool = True,
    ) -> list[dict[str, Any]]:
        active_tasks = self._get_task_pages(
            list_id,
            archived=False,
            include_closed=include_closed,
            include_subtasks=include_subtasks,
            include_tasks_in_multiple_lists=(
                include_tasks_in_multiple_lists
            ),
        )

        all_tasks = list(active_tasks)

        if include_archived:
            archived_tasks = self._get_task_pages(
                list_id,
                archived=True,
                include_closed=include_closed,
                include_subtasks=include_subtasks,
                include_tasks_in_multiple_lists=(
                    include_tasks_in_multiple_lists
                ),
            )

            all_tasks.extend(archived_tasks)

        return self._deduplicate_tasks(
            all_tasks
        )

    def get_task(
        self,
        task_id: str,
        *,
        custom_task_id: bool = False,
        workspace_id: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "include_markdown_description": "true",
            "include_subtasks": "true",
        }

        if custom_task_id:
            if not workspace_id:
                raise ValueError(
                    "workspace_id is required when "
                    "custom_task_id=True."
                )

            params["custom_task_ids"] = "true"
            params["team_id"] = workspace_id

        return self.request(
            "GET",
            f"/task/{task_id}",
            params=params,
        )