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
        print("Could not retrieve Workspaces:")
        print(exc)
        return

    if not workspaces:
        print("No accessible Workspaces were found.")
        return

    for workspace in workspaces:
        workspace_id = str(workspace.get("id"))
        workspace_name = workspace.get(
            "name",
            "Unnamed Workspace",
        )

        print(
            f"\nWORKSPACE: {workspace_name} "
            f"(ID: {workspace_id})"
        )

        try:
            spaces = client.get_spaces(
                workspace_id
            )
        except ClickUpAPIError as exc:
            print("  Could not retrieve Spaces:")
            print(f"  {exc}")
            continue

        for space in spaces:
            space_id = str(space.get("id"))
            space_name = space.get(
                "name",
                "Unnamed Space",
            )

            print(
                f"  SPACE: {space_name} "
                f"(ID: {space_id})"
            )

            try:
                folders = client.get_folders(
                    space_id
                )
            except ClickUpAPIError as exc:
                print(
                    "    Could not retrieve Folders:"
                )
                print(f"    {exc}")
                continue

            for folder in folders:
                folder_id = str(folder.get("id"))
                folder_name = folder.get(
                    "name",
                    "Unnamed Folder",
                )

                print(
                    f"    FOLDER: {folder_name} "
                    f"(ID: {folder_id})"
                )

                try:
                    lists = client.get_folder_lists(
                        folder_id
                    )
                except ClickUpAPIError as exc:
                    print(
                        "      Could not retrieve Lists:"
                    )
                    print(f"      {exc}")
                    continue

                for clickup_list in lists:
                    print(
                        "      LIST: "
                        f"{clickup_list.get('name')} "
                        f"(ID: {clickup_list.get('id')})"
                    )

            try:
                folderless_lists = (
                    client.get_folderless_lists(
                        space_id
                    )
                )
            except ClickUpAPIError as exc:
                print(
                    "    Could not retrieve "
                    "folderless Lists:"
                )
                print(f"    {exc}")
                continue

            for clickup_list in folderless_lists:
                print(
                    "    FOLDERLESS LIST: "
                    f"{clickup_list.get('name')} "
                    f"(ID: {clickup_list.get('id')})"
                )


if __name__ == "__main__":
    main()