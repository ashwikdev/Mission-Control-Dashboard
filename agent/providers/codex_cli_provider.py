"""Read-only Codex CLI structured-output provider."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..config import AgentSettings
from ..contracts import IssueAnalysisContext, IssueAnalysisResult
from ..scoring.quality_scoring import DeterministicFieldScore


logger = logging.getLogger("crd_ai.codex")
_MAX_DIAGNOSTIC_LENGTH = 4000


class CodexProviderError(RuntimeError):
    def __init__(self, message: str, *, code: str = "CODEX_PROVIDER_ERROR") -> None:
        super().__init__(message)
        self.code = code


def _diagnostic_excerpt(value: str | None) -> str:
    """Return a bounded, single-line, token-redacted CLI diagnostic."""
    if not value:
        return "No diagnostic output was returned by the Codex CLI."
    cleaned = re.sub(r"\x1b\[[0-9;]*m", "", value)
    cleaned = re.sub(r"\bsk-[A-Za-z0-9_-]+\b", "sk-***", cleaned)
    cleaned = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*", "Bearer ***", cleaned)
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > _MAX_DIAGNOSTIC_LENGTH:
        cleaned = f"...{cleaned[-_MAX_DIAGNOSTIC_LENGTH:]}"
    return cleaned


def _failure_code(detail: str) -> str:
    normalized = detail.lower()
    if any(token in normalized for token in ("not logged in", "authentication", "unauthorized", "401")):
        return "CODEX_AUTH_REQUIRED"
    if any(token in normalized for token in ("unknown argument", "unexpected argument", "unrecognized option")):
        return "CODEX_CLI_INCOMPATIBLE"
    if any(token in normalized for token in ("output schema", "response_format", "invalid schema")):
        return "CODEX_SCHEMA_REJECTED"
    if any(token in normalized for token in ("rate limit", "too many requests", "429")):
        return "CODEX_RATE_LIMITED"
    if any(token in normalized for token in ("connection", "dns", "network", "timed out", "timeout")):
        return "CODEX_NETWORK_ERROR"
    return "CODEX_EXEC_FAILED"


def _resolve_executable(command: str) -> str | None:
    """Resolve Codex from PATH, an explicit path, or the VS Code extension."""
    configured = Path(command).expanduser()
    if configured.parent != Path(".") and configured.is_file() and os.access(configured, os.X_OK):
        return str(configured)
    discovered = shutil.which(command)
    if discovered:
        return discovered
    if command != "codex":
        return None
    candidates = [
        *Path.home().glob(".vscode/extensions/openai.chatgpt-*/bin/linux-x86_64/codex"),
        *Path.home().glob(".vscode-server/extensions/openai.chatgpt-*/bin/linux-x86_64/codex"),
    ]
    executable_candidates = [path for path in candidates if path.is_file() and os.access(path, os.X_OK)]
    return str(max(executable_candidates, key=lambda path: path.stat().st_mtime)) if executable_candidates else None


def _prompt(context: IssueAnalysisContext, scores: dict[str, DeterministicFieldScore | int]) -> str:
    deterministic = {
        key: value.score if isinstance(value, DeterministicFieldScore) else value
        for key, value in scores.items()
    }
    payload = {"issue": context.model_dump(), "deterministic_documentation_scores": deterministic}
    return f"""Assess the supplied issue's RCA, CA, and PA documentation and return only JSON matching the supplied schema.

Rules:
- Scores measure documentation quality, never technical correctness.
- Do not invent technical causes, files, code, commits, logs, tests, tables, deployments, or runtime evidence.
- Missing fields score 0 with rating \"missing\" and use investigation questions/placeholders.
- Suggested text must preserve supplied facts or use square-bracket placeholders for unknowns.
- Assess RCA, CA, and PA independently; PA should prevent recurrence and differ from CA.
- technical_validation_status must be \"not_performed\" because no repository/runtime evidence was supplied.
- important_limitation must state that repository code, logs, tests, database evidence, and runtime evidence were not reviewed.
- Use confidence values from 0 to 1. Return empty arrays when there are no supported findings.

Issue context:
{json.dumps(payload, indent=2, ensure_ascii=False, default=str)}"""


def analyze_with_codex(
    context: IssueAnalysisContext,
    scores: dict[str, DeterministicFieldScore | int],
    settings: AgentSettings,
) -> IssueAnalysisResult:
    executable = _resolve_executable(settings.codex_command)
    if executable is None:
        raise CodexProviderError(
            "The configured Codex CLI executable is unavailable.",
            code="CODEX_EXECUTABLE_NOT_FOUND",
        )
    schema = IssueAnalysisResult.model_json_schema()
    with tempfile.TemporaryDirectory(prefix="mission_control_ai_") as directory:
        temporary = Path(directory)
        schema_path = temporary / "schema.json"
        output_path = temporary / "result.json"
        schema_path.write_text(json.dumps(schema, indent=2), encoding="utf-8")
        command = [
            executable, "exec", "--sandbox", settings.sandbox,
            "--skip-git-repo-check", "--ephemeral", "--color", "never",
            "--output-schema", str(schema_path), "--output-last-message", str(output_path),
        ]
        if settings.codex_model:
            command.extend(["--model", settings.codex_model])
        command.append("-")
        try:
            completed = subprocess.run(
                command,
                input=_prompt(context, scores),
                text=True,
                capture_output=True,
                timeout=settings.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise CodexProviderError(
                f"Codex CLI timed out after {settings.timeout_seconds} seconds.",
                code="CODEX_TIMEOUT",
            ) from error
        except OSError as error:
            raise CodexProviderError(
                f"Codex CLI could not be started: {error}",
                code="CODEX_START_FAILED",
            ) from error
        if completed.returncode != 0:
            detail = _diagnostic_excerpt(completed.stderr or completed.stdout)
            code = _failure_code(detail)
            logger.error(
                "Codex CLI failed executable=%s returncode=%s code=%s detail=%s",
                executable,
                completed.returncode,
                code,
                detail,
            )
            raise CodexProviderError(
                f"Codex CLI exited with status {completed.returncode}: {detail}",
                code=code,
            )
        raw = output_path.read_text(encoding="utf-8") if output_path.is_file() else completed.stdout
        if not raw or not raw.strip():
            detail = _diagnostic_excerpt(completed.stderr)
            raise CodexProviderError(
                f"Codex CLI completed without a structured result: {detail}",
                code="CODEX_EMPTY_RESULT",
            )
    try:
        return IssueAnalysisResult.model_validate_json(raw.strip())
    except (ValueError, json.JSONDecodeError) as error:
        raise CodexProviderError(
            "Codex returned an invalid structured result.",
            code="CODEX_INVALID_RESULT",
        ) from error
