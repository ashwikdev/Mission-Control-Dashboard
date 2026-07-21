from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Iterator

import requests
from dotenv import load_dotenv
from requests.auth import HTTPBasicAuth


class BitbucketConfigurationError(RuntimeError):
    """Raised when required Bitbucket configuration is missing or invalid."""


class BitbucketAPIError(RuntimeError):
    """Raised when Bitbucket returns an unsuccessful API response."""


@dataclass(frozen=True)
class BitbucketSettings:
    email: str
    api_token: str
    workspace: str
    repositories: tuple[str, ...]
    api_base_url: str
    page_length: int
    max_pages_per_resource: int

    @classmethod
    def from_environment(cls) -> "BitbucketSettings":
        load_dotenv()

        email = os.getenv("BITBUCKET_EMAIL", "").strip()
        api_token = os.getenv("BITBUCKET_API_TOKEN", "").strip()
        workspace = os.getenv("BITBUCKET_WORKSPACE", "").strip()
        api_base_url = os.getenv(
            "BITBUCKET_API_BASE_URL",
            "https://api.bitbucket.org/2.0",
        ).strip().rstrip("/")

        repository_text = os.getenv("BITBUCKET_REPOSITORIES", "")
        repositories = tuple(
            repository.strip()
            for repository in repository_text.split(",")
            if repository.strip()
        )

        try:
            page_length = int(os.getenv("BITBUCKET_PAGE_LENGTH", "50"))
            max_pages = int(
                os.getenv("BITBUCKET_MAX_PAGES_PER_RESOURCE", "5")
            )
        except ValueError as exc:
            raise BitbucketConfigurationError(
                "BITBUCKET_PAGE_LENGTH and "
                "BITBUCKET_MAX_PAGES_PER_RESOURCE must be integers."
            ) from exc

        missing: list[str] = []

        if not email:
            missing.append("BITBUCKET_EMAIL")

        if not api_token:
            missing.append("BITBUCKET_API_TOKEN")

        if not workspace:
            missing.append("BITBUCKET_WORKSPACE")

        if not repositories:
            missing.append("BITBUCKET_REPOSITORIES")

        if missing:
            raise BitbucketConfigurationError(
                "Missing required environment variables: "
                + ", ".join(missing)
            )

        if page_length < 1 or page_length > 100:
            raise BitbucketConfigurationError(
                "BITBUCKET_PAGE_LENGTH must be between 1 and 100."
            )

        if max_pages < 1:
            raise BitbucketConfigurationError(
                "BITBUCKET_MAX_PAGES_PER_RESOURCE must be at least 1."
            )

        return cls(
            email=email,
            api_token=api_token,
            workspace=workspace,
            repositories=repositories,
            api_base_url=api_base_url,
            page_length=page_length,
            max_pages_per_resource=max_pages,
        )


class BitbucketClient:
    """
    Read-only Bitbucket Cloud REST API client.

    This client deliberately exposes only GET-based operations.
    It does not implement repository writes, branch creation,
    commits, merges, pull-request creation, or deletion.
    """

    def __init__(self, settings: BitbucketSettings) -> None:
        self.settings = settings

        self.session = requests.Session()
        self.session.auth = HTTPBasicAuth(
            settings.email,
            settings.api_token,
        )
        self.session.headers.update(
            {
                "Accept": "application/json",
                "User-Agent": "customer-defect-agent/1.0",
            }
        )

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "BitbucketClient":
        return self

    def __exit__(
        self,
        exc_type: object,
        exc_value: object,
        traceback: object,
    ) -> None:
        self.close()

    def _build_repository_url(
        self,
        repository_slug: str,
        suffix: str = "",
    ) -> str:
        repository_slug = repository_slug.strip()

        if not repository_slug:
            raise ValueError("repository_slug cannot be empty.")

        base = (
            f"{self.settings.api_base_url}/repositories/"
            f"{self.settings.workspace}/{repository_slug}"
        )

        if not suffix:
            return base

        return f"{base}/{suffix.lstrip('/')}"

    def _get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            response = self.session.get(
                url,
                params=params,
                timeout=(10, 60),
            )
        except requests.RequestException as exc:
            raise BitbucketAPIError(
                f"Could not connect to Bitbucket: {exc}"
            ) from exc

        if response.status_code == 401:
            raise BitbucketAPIError(
                "Bitbucket returned 401 Unauthorized. Check "
                "BITBUCKET_EMAIL and BITBUCKET_API_TOKEN."
            )

        if response.status_code == 403:
            raise BitbucketAPIError(
                "Bitbucket returned 403 Forbidden. The token or account "
                "does not have permission for this resource."
            )

        if response.status_code == 404:
            raise BitbucketAPIError(
                f"Bitbucket returned 404 Not Found for: {response.url}"
            )

        if not response.ok:
            body = response.text[:1000]

            raise BitbucketAPIError(
                "Bitbucket request failed. "
                f"Status: {response.status_code}. "
                f"URL: {response.url}. "
                f"Response: {body}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise BitbucketAPIError(
                f"Bitbucket did not return valid JSON for: {response.url}"
            ) from exc

        if not isinstance(payload, dict):
            raise BitbucketAPIError(
                f"Unexpected Bitbucket response for: {response.url}"
            )

        return payload

    def _iter_paginated(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        max_pages: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        page_limit = (
            max_pages
            if max_pages is not None
            else self.settings.max_pages_per_resource
        )

        if page_limit < 1:
            return

        current_url: str | None = url
        current_params = dict(params or {})
        current_params.setdefault(
            "pagelen",
            self.settings.page_length,
        )

        page_number = 0

        while current_url and page_number < page_limit:
            payload = self._get_json(
                current_url,
                params=current_params if page_number == 0 else None,
            )

            values = payload.get("values", [])

            if not isinstance(values, list):
                raise BitbucketAPIError(
                    f"Expected a values list from: {current_url}"
                )

            for item in values:
                if isinstance(item, dict):
                    yield item

            next_url = payload.get("next")

            current_url = (
                next_url
                if isinstance(next_url, str) and next_url
                else None
            )

            current_params = {}
            page_number += 1

    def get_repository(
        self,
        repository_slug: str,
    ) -> dict[str, Any]:
        url = self._build_repository_url(repository_slug)
        return self._get_json(url)

    def iter_branches(
        self,
        repository_slug: str,
        *,
        max_pages: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        url = self._build_repository_url(
            repository_slug,
            "refs/branches",
        )

        yield from self._iter_paginated(
            url,
            max_pages=max_pages,
        )

    def iter_commits(
        self,
        repository_slug: str,
        *,
        revision: str | None = None,
        max_pages: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        suffix = "commits"

        if revision:
            suffix = f"commits/{revision}"

        url = self._build_repository_url(
            repository_slug,
            suffix,
        )

        yield from self._iter_paginated(
            url,
            max_pages=max_pages,
        )

    def iter_pull_requests(
        self,
        repository_slug: str,
        *,
        state: str = "ALL",
        max_pages: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        url = self._build_repository_url(
            repository_slug,
            "pullrequests",
        )

        yield from self._iter_paginated(
            url,
            params={"state": state},
            max_pages=max_pages,
        )

    def get_pull_request(
        self,
        repository_slug: str,
        pull_request_id: int,
    ) -> dict[str, Any]:
        url = self._build_repository_url(
            repository_slug,
            f"pullrequests/{pull_request_id}",
        )

        return self._get_json(url)

    def iter_pull_request_diffstat(
        self,
        repository_slug: str,
        pull_request_id: int,
        *,
        max_pages: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        url = self._build_repository_url(
            repository_slug,
            f"pullrequests/{pull_request_id}/diffstat",
        )

        yield from self._iter_paginated(
            url,
            max_pages=max_pages,
        )