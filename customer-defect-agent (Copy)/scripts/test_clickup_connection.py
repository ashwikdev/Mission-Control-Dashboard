from __future__ import annotations

import json

import requests

from app.config import get_settings


CLICKUP_WORKSPACES_URL = (
    "https://api.clickup.com/api/v2/team"
)


def main() -> None:
    settings = get_settings()

    headers = {
        "Authorization": settings.clickup_api_token,
        "Accept": "application/json",
    }

    print("Connecting to ClickUp...")

    try:
        response = requests.get(
            CLICKUP_WORKSPACES_URL,
            headers=headers,
            timeout=settings.request_timeout,
        )
    except requests.Timeout:
        print(
            "The ClickUp request timed out after "
            f"{settings.request_timeout} seconds."
        )
        return
    except requests.ConnectionError as exc:
        print("Could not connect to ClickUp.")
        print("Connection error:", exc)
        return
    except requests.RequestException as exc:
        print("The ClickUp request failed.")
        print("Reason:", exc)
        return

    print("HTTP status:", response.status_code)

    if response.status_code == 200:
        try:
            data = response.json()
        except ValueError:
            print(
                "ClickUp returned a successful response, "
                "but it was not valid JSON."
            )
            print(response.text)
            return

        workspaces = data.get("teams", [])

        if not workspaces:
            print(
                "Connection succeeded, but no accessible "
                "ClickUp Workspaces were returned."
            )
            return

        print("\nAccessible ClickUp Workspaces:")

        for workspace in workspaces:
            workspace_name = workspace.get(
                "name",
                "Unnamed Workspace",
            )
            workspace_id = workspace.get(
                "id",
                "Unknown ID",
            )

            print(
                f"- {workspace_name} "
                f"(ID: {workspace_id})"
            )

        return

    print("\nClickUp request failed.")

    try:
        error_data = response.json()
        print(
            json.dumps(
                error_data,
                indent=2,
            )
        )
    except ValueError:
        print(response.text)


if __name__ == "__main__":
    main()