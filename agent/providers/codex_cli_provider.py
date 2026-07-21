"""Read-only Codex CLI structured-output provider."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..config import AgentSettings
from ..contracts import IssueAnalysisContext, IssueAnalysisResult
from ..scoring.quality_scoring import DeterministicFieldScore


class CodexProviderError(RuntimeError):
    pass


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
        raise CodexProviderError("The configured Codex CLI executable is unavailable.")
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
        except (OSError, subprocess.TimeoutExpired) as error:
            raise CodexProviderError("Codex analysis could not be completed.") from error
        if completed.returncode != 0:
            raise CodexProviderError("Codex analysis failed; inspect worker logs.")
        raw = output_path.read_text(encoding="utf-8") if output_path.is_file() else completed.stdout
    try:
        return IssueAnalysisResult.model_validate_json(raw.strip())
    except (ValueError, json.JSONDecodeError) as error:
        raise CodexProviderError("Codex returned an invalid structured result.") from error
