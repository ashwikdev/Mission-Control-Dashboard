from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(dotenv_path=ENV_FILE)


@dataclass(frozen=True)
class Settings:
    clickup_api_token: str
    request_timeout: int

    codex_command: str
    codex_review_timeout: int
    codex_model: str | None
    codex_sandbox: str


def required_environment_variable(
    name: str,
) -> str:
    value = os.getenv(name, "").strip()

    if not value:
        raise RuntimeError(
            f"{name} is missing from the .env file."
        )

    return value


def positive_integer_environment_variable(
    name: str,
    default: str,
) -> int:
    value_text = os.getenv(
        name,
        default,
    ).strip()

    try:
        value = int(value_text)
    except ValueError as exc:
        raise RuntimeError(
            f"{name} must be a whole number."
        ) from exc

    if value <= 0:
        raise RuntimeError(
            f"{name} must be greater than zero."
        )

    return value


def optional_environment_variable(
    name: str,
) -> str | None:
    value = os.getenv(
        name,
        "",
    ).strip()

    return value or None


def get_settings() -> Settings:
    clickup_api_token = required_environment_variable(
        "CLICKUP_API_TOKEN"
    )

    request_timeout = (
        positive_integer_environment_variable(
            "REQUEST_TIMEOUT",
            "30",
        )
    )

    codex_command = os.getenv(
        "CODEX_COMMAND",
        "codex",
    ).strip()

    if not codex_command:
        raise RuntimeError(
            "CODEX_COMMAND cannot be empty."
        )

    codex_review_timeout = (
        positive_integer_environment_variable(
            "CODEX_REVIEW_TIMEOUT",
            "300",
        )
    )

    codex_model = optional_environment_variable(
        "CODEX_MODEL"
    )

    codex_sandbox = os.getenv(
        "CODEX_SANDBOX",
        "read-only",
    ).strip()

    allowed_sandboxes = {
        "read-only",
    }

    if codex_sandbox not in allowed_sandboxes:
        raise RuntimeError(
            "CODEX_SANDBOX must be read-only for "
            "this application."
        )

    return Settings(
        clickup_api_token=clickup_api_token,
        request_timeout=request_timeout,
        codex_command=codex_command,
        codex_review_timeout=codex_review_timeout,
        codex_model=codex_model,
        codex_sandbox=codex_sandbox,
    )