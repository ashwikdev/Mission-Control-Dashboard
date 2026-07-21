from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

from app.bitbucket.client import BitbucketClient


STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "this",
    "to",
    "with",
}


@dataclass(frozen=True)
class TaskSearchInput:
    task_id: str
    title: str
    custom_id: str | None = None

    @property
    def clickup_reference(self) -> str:
        task_id = self.task_id.strip()

        if task_id.upper().startswith("CU-"):
            return task_id

        return f"CU-{task_id}"


@dataclass(frozen=True)
class BitbucketMatch:
    repository: str
    resource_type: str
    identifier: str
    title: str
    score: int
    reasons: tuple[str, ...]
    url: str | None = None
    branch_name: str | None = None
    commit_hash: str | None = None
    pull_request_id: int | None = None
    state: str | None = None


def normalize_text(value: str | None) -> str:
    if not value:
        return ""

    normalized = value.casefold()
    normalized = re.sub(r"[_/\\\-]+", " ", normalized)
    normalized = re.sub(r"[^a-z0-9\s]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized)

    return normalized.strip()


def compact_text(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "", normalize_text(value))


def extract_title_keywords(title: str) -> tuple[str, ...]:
    words = re.findall(r"[a-z0-9]+", normalize_text(title))

    useful_words: list[str] = []

    for word in words:
        if word in STOP_WORDS:
            continue

        if len(word) < 3:
            continue

        if word not in useful_words:
            useful_words.append(word)

    return tuple(useful_words)


def extract_html_url(payload: dict[str, Any]) -> str | None:
    links = payload.get("links")

    if not isinstance(links, dict):
        return None

    html = links.get("html")

    if not isinstance(html, dict):
        return None

    href = html.get("href")

    return href if isinstance(href, str) else None


class BitbucketTaskSearchService:
    def __init__(self, client: BitbucketClient) -> None:
        self.client = client

    def search_all_repositories(
        self,
        task: TaskSearchInput,
    ) -> list[BitbucketMatch]:
        matches: list[BitbucketMatch] = []

        for repository in self.client.settings.repositories:
            matches.extend(
                self.search_repository(
                    repository=repository,
                    task=task,
                )
            )

        matches.sort(
            key=lambda item: (
                item.score,
                item.repository,
                item.resource_type,
            ),
            reverse=True,
        )

        return matches

    def search_repository(
        self,
        repository: str,
        task: TaskSearchInput,
    ) -> list[BitbucketMatch]:
        matches: list[BitbucketMatch] = []

        for branch in self.client.iter_branches(repository):
            match = self._score_branch(
                repository=repository,
                branch=branch,
                task=task,
            )

            if match is not None:
                matches.append(match)

        for commit in self.client.iter_commits(repository):
            match = self._score_commit(
                repository=repository,
                commit=commit,
                task=task,
            )

            if match is not None:
                matches.append(match)

        for pull_request in self.client.iter_pull_requests(repository):
            match = self._score_pull_request(
                repository=repository,
                pull_request=pull_request,
                task=task,
            )

            if match is not None:
                matches.append(match)

        return matches

    def _score_text(
        self,
        text_values: Iterable[str | None],
        task: TaskSearchInput,
    ) -> tuple[int, tuple[str, ...]]:
        joined_text = " ".join(
            value for value in text_values if value
        )

        normalized_candidate = normalize_text(joined_text)
        compact_candidate = compact_text(joined_text)

        raw_task_id = task.task_id.strip()
        clickup_reference = task.clickup_reference
        custom_id = (task.custom_id or "").strip()
        normalized_title = normalize_text(task.title)
        title_keywords = extract_title_keywords(task.title)

        score = 0
        reasons: list[str] = []

        if raw_task_id:
            normalized_raw_id = normalize_text(raw_task_id)
            compact_raw_id = compact_text(raw_task_id)

            if normalized_raw_id in normalized_candidate:
                score += 90
                reasons.append("Exact raw ClickUp task ID matched.")
            elif compact_raw_id and compact_raw_id in compact_candidate:
                score += 85
                reasons.append(
                    "Normalized raw ClickUp task ID matched."
                )

        normalized_reference = normalize_text(clickup_reference)
        compact_reference = compact_text(clickup_reference)

        if normalized_reference in normalized_candidate:
            score += 100
            reasons.append("Exact CU-prefixed task reference matched.")
        elif (
            compact_reference
            and compact_reference in compact_candidate
        ):
            score += 95
            reasons.append(
                "Normalized CU-prefixed task reference matched."
            )

        if custom_id:
            normalized_custom_id = normalize_text(custom_id)
            compact_custom_id = compact_text(custom_id)

            if normalized_custom_id in normalized_candidate:
                score += 110
                reasons.append("Exact custom task ID matched.")
            elif (
                compact_custom_id
                and compact_custom_id in compact_candidate
            ):
                score += 105
                reasons.append(
                    "Normalized custom task ID matched."
                )

        if normalized_title and normalized_title in normalized_candidate:
            score += 80
            reasons.append("Exact task title matched.")

        matched_keywords = [
            keyword
            for keyword in title_keywords
            if keyword in normalized_candidate
        ]

        if matched_keywords:
            keyword_score = min(len(matched_keywords) * 10, 50)
            score += keyword_score
            reasons.append(
                "Task-title keywords matched: "
                + ", ".join(matched_keywords)
                + "."
            )

        return score, tuple(reasons)

    def _score_branch(
        self,
        repository: str,
        branch: dict[str, Any],
        task: TaskSearchInput,
    ) -> BitbucketMatch | None:
        branch_name = str(branch.get("name") or "").strip()

        score, reasons = self._score_text(
            [branch_name],
            task,
        )

        if score <= 0:
            return None

        target = branch.get("target")
        commit_hash: str | None = None

        if isinstance(target, dict):
            target_hash = target.get("hash")

            if isinstance(target_hash, str):
                commit_hash = target_hash

        return BitbucketMatch(
            repository=repository,
            resource_type="branch",
            identifier=branch_name,
            title=branch_name,
            score=score,
            reasons=reasons,
            url=extract_html_url(branch),
            branch_name=branch_name,
            commit_hash=commit_hash,
        )

    def _score_commit(
        self,
        repository: str,
        commit: dict[str, Any],
        task: TaskSearchInput,
    ) -> BitbucketMatch | None:
        commit_hash = str(commit.get("hash") or "").strip()
        message = str(commit.get("message") or "").strip()

        score, reasons = self._score_text(
            [message],
            task,
        )

        if score <= 0:
            return None

        first_line = message.splitlines()[0] if message else commit_hash

        return BitbucketMatch(
            repository=repository,
            resource_type="commit",
            identifier=commit_hash[:12],
            title=first_line,
            score=score,
            reasons=reasons,
            url=extract_html_url(commit),
            commit_hash=commit_hash,
        )

    def _score_pull_request(
        self,
        repository: str,
        pull_request: dict[str, Any],
        task: TaskSearchInput,
    ) -> BitbucketMatch | None:
        pull_request_id_value = pull_request.get("id")

        if not isinstance(pull_request_id_value, int):
            return None

        title = str(pull_request.get("title") or "").strip()
        description = str(
            pull_request.get("description") or ""
        ).strip()
        state = str(pull_request.get("state") or "").strip()

        source = pull_request.get("source")
        branch_name: str | None = None

        if isinstance(source, dict):
            branch = source.get("branch")

            if isinstance(branch, dict):
                name = branch.get("name")

                if isinstance(name, str):
                    branch_name = name

        score, reasons = self._score_text(
            [
                title,
                description,
                branch_name,
            ],
            task,
        )

        if score <= 0:
            return None

        # PR matches are particularly useful because they provide
        # changed-file and diff endpoints.
        score += 15
        reasons = reasons + (
            "Pull request match receives a contextual bonus.",
        )

        return BitbucketMatch(
            repository=repository,
            resource_type="pull_request",
            identifier=f"PR #{pull_request_id_value}",
            title=title,
            score=score,
            reasons=reasons,
            url=extract_html_url(pull_request),
            branch_name=branch_name,
            pull_request_id=pull_request_id_value,
            state=state,
        )