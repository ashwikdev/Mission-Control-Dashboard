from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.bitbucket.client import (
    BitbucketAPIError,
    BitbucketClient,
    BitbucketConfigurationError,
    BitbucketSettings,
)
from app.bitbucket.search_service import (
    BitbucketMatch,
    BitbucketTaskSearchService,
    TaskSearchInput,
)


def prompt_required(label: str) -> str:
    while True:
        value = input(label).strip()

        if value:
            return value

        print("This value is required. Please try again.")


def print_match(index: int, match: BitbucketMatch) -> None:
    print()
    print("=" * 80)
    print(f"Match #{index}")
    print("=" * 80)
    print(f"Repository:     {match.repository}")
    print(f"Resource type: {match.resource_type}")
    print(f"Identifier:    {match.identifier}")
    print(f"Title:         {match.title}")
    print(f"Score:         {match.score}")

    if match.state:
        print(f"State:         {match.state}")

    if match.branch_name:
        print(f"Branch:        {match.branch_name}")

    if match.commit_hash:
        print(f"Commit hash:   {match.commit_hash}")

    if match.url:
        print(f"Bitbucket URL: {match.url}")

    print("Reasons:")

    for reason in match.reasons:
        print(f"  - {reason}")


def main() -> int:
    print("Bitbucket task-to-development-work search")
    print()

    task_id = prompt_required(
        "Enter the raw ClickUp task ID: "
    )

    custom_id_input = input(
        "Enter the custom task ID, or press Enter if none: "
    ).strip()

    title = prompt_required(
        "Enter the exact ClickUp task title: "
    )

    task = TaskSearchInput(
        task_id=task_id,
        custom_id=custom_id_input or None,
        title=title,
    )

    try:
        settings = BitbucketSettings.from_environment()

        print()
        print("Configuration loaded.")
        print(f"Workspace: {settings.workspace}")
        print(
            "Repositories: "
            + ", ".join(settings.repositories)
        )
        print(
            "Maximum pages per resource: "
            f"{settings.max_pages_per_resource}"
        )
        print(
            "Items requested per page: "
            f"{settings.page_length}"
        )
        print()
        print("Searching Bitbucket. This may take some time...")

        with BitbucketClient(settings) as client:
            search_service = BitbucketTaskSearchService(client)

            matches = search_service.search_all_repositories(task)

    except BitbucketConfigurationError as exc:
        print()
        print(f"Configuration error: {exc}")
        return 1

    except BitbucketAPIError as exc:
        print()
        print(f"Bitbucket API error: {exc}")
        return 1

    except KeyboardInterrupt:
        print()
        print("Search cancelled.")
        return 130

    print()
    print(f"Total matches found: {len(matches)}")

    if not matches:
        print()
        print(
            "No matching branch, commit or pull request was found "
            "within the configured search pages."
        )
        print(
            "This does not prove that no match exists. The relevant "
            "activity may be older than the current pagination limit, "
            "or the developer may not have used the task ID or title."
        )
        return 0

    top_matches = matches[:20]

    for index, match in enumerate(top_matches, start=1):
        print_match(index, match)

    if len(matches) > len(top_matches):
        print()
        print(
            f"Only the top {len(top_matches)} of "
            f"{len(matches)} matches were displayed."
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())