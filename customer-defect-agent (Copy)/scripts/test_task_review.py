import json
from dataclasses import asdict

from app.clickup.client import (
    ClickUpAPIError,
    ClickUpClient,
)
from app.config import get_settings
from app.services.task_review_service import (
    review_task,
)


def main() -> None:
    settings = get_settings()

    task_id = input(
        "Enter a ClickUp task ID or custom task ID: "
    ).strip()

    if not task_id:
        print("Task ID cannot be empty.")
        return

    workspace_id = input(
        "Enter the Workspace ID: "
    ).strip()

    if not workspace_id:
        print("Workspace ID cannot be empty.")
        return

    is_custom_task_id = "-" in task_id

    client = ClickUpClient(
        api_token=settings.clickup_api_token,
        timeout=settings.request_timeout,
    )

    try:
        task = client.get_task(
            task_id,
            custom_task_id=is_custom_task_id,
            workspace_id=workspace_id,
        )
    except (
        ClickUpAPIError,
        ValueError,
    ) as exc:
        print("Could not retrieve the task:")
        print(exc)
        return

    review = review_task(task)

    print(
        json.dumps(
            asdict(review),
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()