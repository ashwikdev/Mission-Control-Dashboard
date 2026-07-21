from app.clickup.client import (
    ClickUpAPIError,
    ClickUpClient,
)
from app.config import get_settings


def main() -> None:
    settings = get_settings()

    if not settings.clickup_workspace_id:
        print(
            "CLICKUP_WORKSPACE_ID is missing "
            "from the .env file."
        )
        return

    client = ClickUpClient(
        api_token=settings.clickup_api_token,
        timeout=settings.request_timeout,
    )

    try:
        spaces = client.get_spaces(
            settings.clickup_workspace_id
        )
    except ClickUpAPIError as exc:
        print("Could not retrieve ClickUp Spaces:")
        print(exc)
        return

    if not spaces:
        print(
            "No accessible Spaces were found "
            "inside this Workspace."
        )
        return

    print("Accessible ClickUp Spaces:")

    for space in spaces:
        space_name = space.get(
            "name",
            "Unnamed Space",
        )
        space_id = space.get(
            "id",
            "Unknown ID",
        )

        print(
            f"- {space_name} "
            f"(ID: {space_id})"
        )


if __name__ == "__main__":
    main()