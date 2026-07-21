"""Agent-only Codex runtime settings."""

from __future__ import annotations

import os
from dataclasses import dataclass

try:
    import secrets_local
except ImportError:  # pragma: no cover - deployment configuration error path
    secrets_local = object()


def _setting(name: str, default: str) -> str:
    return str(os.getenv(name, getattr(secrets_local, name, default))).strip()


@dataclass(frozen=True)
class AgentSettings:
    codex_command: str = _setting("CODEX_COMMAND", "codex")
    codex_model: str | None = _setting("CODEX_MODEL", "") or None
    timeout_seconds: int = int(_setting("CODEX_REVIEW_TIMEOUT", "300"))
    sandbox: str = _setting("CODEX_SANDBOX", "read-only")
    prompt_version: str = _setting("AI_PROMPT_VERSION", "1")
    rubric_version: str = _setting("AI_RUBRIC_VERSION", "1")
