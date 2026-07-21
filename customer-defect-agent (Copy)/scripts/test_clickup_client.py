from app.clickup.client import (
    ClickUpAPIError,
    ClickUpClient,
)
from app.config import get_settings


def main() -> None:
    settings = get_settings()

    client = ClickUpClient(
        api_token=settings.clickup_api_token,
        timeout=settings.request_timeout,
    )

    try:
        workspaces = client.get_workspaces()
    except ClickUpAPIError as exc:
        print("ClickUp API error:")
        print(exc)
        return

    if not workspaces:
        print("No accessible Workspaces were found.")
        return

    print("Accessible ClickUp Workspaces:")

    for workspace in workspaces:
        print(
            f"- {workspace.get('name')} "
            f"(ID: {workspace.get('id')})"
        )


if __name__ == "__main__":
    main()