from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.ai_review_models import AITaskAssessment
from app.config import PROJECT_ROOT, Settings
from app.models import TaskReview


class AIReviewError(RuntimeError):
    """
    Raised when a Codex AI review cannot be completed.
    """


ALLOWED_SUPPORTING_FIELD_NAMES = {
    "severity",
    "component",
    "issue type - web",
    "prod_incident",
    "downtime (mins)",
    "test cases link",
    "acceptance criteria",
    "environment",
}


def normalize_field_name(
    value: str,
) -> str:
    """
    Normalize a ClickUp Custom Field name so it can be
    compared safely against the allowed-field list.
    """

    return " ".join(
        value.strip().casefold().split()
    )


def select_supporting_custom_fields(
    custom_fields: dict[str, Any],
) -> dict[str, Any]:
    """
    Return only Custom Fields that may help with the
    RCA, Corrective Action, and Preventive Action review.

    This prevents unrelated ClickUp fields from making
    the Codex prompt unnecessarily large.
    """

    selected: dict[str, Any] = {}

    for name, value in custom_fields.items():
        normalized_name = normalize_field_name(
            name
        )

        if (
            normalized_name
            not in ALLOWED_SUPPORTING_FIELD_NAMES
        ):
            continue

        selected[name] = value

    return selected


def build_ai_review_prompt(
    review: TaskReview,
) -> str:
    """
    Build the instructions and ClickUp payload sent to
    Codex for documentation-quality analysis.
    """

    supporting_fields = (
        select_supporting_custom_fields(
            review.custom_fields
        )
    )

    payload = {
        "task": {
            "id": review.task_id,
            "name": review.task_name,
            "status": review.status,
            "priority": review.priority,
            "description": review.description,
            "url": review.task_url,
        },
        "existing_documentation": {
            "root_cause_analysis": (
                review.root_cause_analysis.value
            ),
            "corrective_action": (
                review.corrective_action.value
            ),
            "preventive_action": (
                review.preventive_action.value
            ),
        },
        "documentation_sources": {
            "root_cause_analysis": {
                "source": (
                    review.root_cause_analysis.source
                ),
                "source_name": (
                    review
                    .root_cause_analysis
                    .source_name
                ),
            },
            "corrective_action": {
                "source": (
                    review.corrective_action.source
                ),
                "source_name": (
                    review
                    .corrective_action
                    .source_name
                ),
            },
            "preventive_action": {
                "source": (
                    review.preventive_action.source
                ),
                "source_name": (
                    review
                    .preventive_action
                    .source_name
                ),
            },
        },
        "deterministic_documentation_scores": {
            "root_cause_analysis": (
                review.rca_quality_score
            ),
            "corrective_action": (
                review
                .corrective_action_quality_score
            ),
            "preventive_action": (
                review
                .preventive_action_quality_score
            ),
            "overall": (
                review.overall_quality_score
            ),
        },
        "supporting_clickup_fields": (
            supporting_fields
        ),
        "existing_findings": (
            review.findings
        ),
    }

    task_json = json.dumps(
        payload,
        indent=2,
        ensure_ascii=False,
        default=str,
    )

    return f"""
You are reviewing defect documentation from ClickUp.

Your task is limited to documentation-quality analysis.

You have not received repository source code, application logs,
test results, database records, production telemetry, deployment
history, runtime reproduction evidence, or other technical evidence.

The final response must be only a JSON object matching the supplied
JSON Schema. Do not include Markdown fences, introductory text, or
explanations outside the JSON object.

Follow these rules:

1. Assess Root Cause Analysis, Corrective Action, and Preventive
   Action separately.

2. Give each field a documentation-quality score from 0 to 100.

3. The score must describe documentation quality only. It must not
   be described as a technical-correctness score.

4. Do not claim that the documented root cause is factually correct.

5. Do not invent a technical cause.

6. Any technical detail not explicitly present in the supplied
   ClickUp data must be treated as unknown.

7. Do not convert a possible explanation into a confirmed statement.

8. Unresolved technical details must be expressed as:
   - a direct question;
   - an explicitly stated unknown;
   - a clearly labelled hypothesis; or
   - a placeholder requiring investigation.

9. Do not state that a component, database table, code path,
   template, API, service, configuration, class, function, commit,
   deployment, or file caused the issue unless the supplied ClickUp
   data explicitly states it.

10. Missing-information items should preferably be direct
    investigation questions beginning with What, Why, Which, Where,
    When, or How.

11. A missing RCA, Corrective Action, or Preventive Action must
    receive a score of 0 and the rating "missing".

12. A vague field should receive a low score.

13. Root Cause Analysis should explain why the defect occurred.
    Merely repeating the observed symptom is not a sufficient RCA.

14. Corrective Action should explain what corrected, or will
    correct, the current issue.

15. Preventive Action should explain how recurrence will be reduced.
    It should normally be different from the Corrective Action.

16. Use only the supplied ClickUp information.

17. Where information is insufficient, list the questions that
    must be answered before a factual RCA, Corrective Action, or
    Preventive Action can be written.

18. Suggested improvements must either:
    - improve the existing wording without changing its facts; or
    - provide a clearly labelled template containing placeholders.

19. Use square brackets for unknown placeholders. Examples:
    [affected component]
    [verified technical cause]
    [supporting evidence]
    [corrective change]
    [preventive control]
    [verification method]

20. Never fabricate file names, code paths, classes, functions,
    commits, logs, tests, database tables, API behaviour, deployment
    details, or runtime evidence.

21. A task description may describe only the symptom. Do not assume
    that an item mentioned in the description caused the defect.

22. When a field is empty, do not produce a completed factual answer.
    Instead provide:
    - a score of 0;
    - the rating "missing";
    - an explanation that the documentation is missing;
    - investigation questions; and
    - a template containing placeholders.

23. Set technical_validation_status to "not_performed" unless the
    supplied material contains actual technical evidence. Because
    this prompt contains only ClickUp documentation, technical
    validation has not been performed.

24. The important_limitation value must explicitly explain that
    repository code, logs, tests, database evidence, and runtime
    evidence have not been reviewed.

25. The deterministic scores are provided as an additional signal.
    Perform an independent assessment and do not automatically copy
    those scores.

Examples of acceptable missing-information questions:

- What caused the incorrect value to be selected?
- Which component is responsible for the observed behaviour?
- What evidence confirms the documented root cause?
- How was the corrective change verified?
- What control will prevent the same defect from recurring?

Examples of unacceptable unsupported conclusions:

- The template renderer caused the defect.
- The database mapping was incorrect.
- The branch configuration was missing.
- The code failed to fetch the correct value.
- The API returned the wrong response.

ClickUp task data:

{task_json}
""".strip()


def find_codex_executable(
    configured_command: str,
) -> str:
    """
    Resolve the configured Codex command to an executable path.
    """

    command_path = Path(
        configured_command
    ).expanduser()

    if command_path.is_absolute():
        if not command_path.exists():
            raise AIReviewError(
                "The configured Codex executable does "
                f"not exist: {command_path}"
            )

        if not command_path.is_file():
            raise AIReviewError(
                "The configured Codex path is not a "
                f"file: {command_path}"
            )

        return str(command_path)

    executable = shutil.which(
        configured_command
    )

    if executable is None:
        raise AIReviewError(
            "The Codex CLI executable was not found. "
            "Run 'which codex' in the same terminal "
            "used to start Streamlit. Also confirm that "
            "CODEX_COMMAND is correct in the .env file."
        )

    return executable


def build_codex_command(
    settings: Settings,
    schema_path: Path,
    output_path: Path,
) -> list[str]:
    """
    Build the exact codex exec command used for a task review.
    """

    executable = find_codex_executable(
        settings.codex_command
    )

    command = [
        executable,
        "exec",
        "--sandbox",
        settings.codex_sandbox,
        "--skip-git-repo-check",
        "--ephemeral",
        "--color",
        "never",
        "--cd",
        str(PROJECT_ROOT),
        "--output-schema",
        str(schema_path),
        "--output-last-message",
        str(output_path),
    ]

    if settings.codex_model:
        command.extend(
            [
                "--model",
                settings.codex_model,
            ]
        )

    # A single dash means that Codex reads the prompt from stdin.
    # This avoids quoting problems with long multiline prompts.
    command.append("-")

    return command


def remove_markdown_code_fence(
    output_text: str,
) -> str:
    """
    Remove a Markdown JSON code fence if a model returns one
    despite being instructed to return plain JSON.
    """

    stripped = output_text.strip()

    if not stripped.startswith("```"):
        return stripped

    lines = stripped.splitlines()

    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]

    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]

    return "\n".join(lines).strip()


def read_codex_output(
    output_path: Path,
    standard_output: str,
) -> str:
    """
    Read the final Codex response.

    --output-last-message is preferred because normal stdout may
    contain status information rather than only the final answer.
    """

    if output_path.is_file():
        output_text = output_path.read_text(
            encoding="utf-8"
        ).strip()

        if output_text:
            return remove_markdown_code_fence(
                output_text
            )

    fallback_output = standard_output.strip()

    if fallback_output:
        return remove_markdown_code_fence(
            fallback_output
        )

    raise AIReviewError(
        "Codex completed without returning a final response."
    )


def build_cli_error_message(
    return_code: int,
    standard_output: str,
    standard_error: str,
) -> str:
    """
    Build a useful error message without returning an
    unnecessarily large amount of terminal output.
    """

    details = (
        standard_error.strip()
        or standard_output.strip()
        or "No error details were returned."
    )

    maximum_length = 4000

    if len(details) > maximum_length:
        details = (
            details[:maximum_length]
            + "\n...[output shortened]"
        )

    return (
        "Codex CLI review failed with exit code "
        f"{return_code}.\n\n{details}"
    )


def review_with_codex(
    review: TaskReview,
    settings: Settings,
) -> AITaskAssessment:
    """
    Run a structured Codex review and validate the final
    response using the AITaskAssessment Pydantic model.
    """

    prompt = build_ai_review_prompt(
        review
    )

    response_schema = (
        AITaskAssessment.model_json_schema()
    )

    with tempfile.TemporaryDirectory(
        prefix="clickup_codex_review_"
    ) as temporary_directory:
        temporary_path = Path(
            temporary_directory
        )

        schema_path = (
            temporary_path
            / "ai_review_schema.json"
        )

        output_path = (
            temporary_path
            / "codex_last_message.json"
        )

        schema_path.write_text(
            json.dumps(
                response_schema,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        command = build_codex_command(
            settings=settings,
            schema_path=schema_path,
            output_path=output_path,
        )

        try:
            completed_process = subprocess.run(
                command,
                input=prompt,
                text=True,
                capture_output=True,
                cwd=str(PROJECT_ROOT),
                timeout=(
                    settings.codex_review_timeout
                ),
                check=False,
            )

        except subprocess.TimeoutExpired as exc:
            raise AIReviewError(
                "Codex did not finish within "
                f"{settings.codex_review_timeout} seconds. "
                "Increase CODEX_REVIEW_TIMEOUT in .env "
                "if reviews consistently require more time."
            ) from exc

        except FileNotFoundError as exc:
            raise AIReviewError(
                "The Codex executable could not be started. "
                "Confirm that Codex is installed and available "
                "in PATH."
            ) from exc

        except OSError as exc:
            raise AIReviewError(
                "The Codex CLI process could not be started: "
                f"{exc}"
            ) from exc

        if completed_process.returncode != 0:
            raise AIReviewError(
                build_cli_error_message(
                    return_code=(
                        completed_process.returncode
                    ),
                    standard_output=(
                        completed_process.stdout
                    ),
                    standard_error=(
                        completed_process.stderr
                    ),
                )
            )

        output_text = read_codex_output(
            output_path=output_path,
            standard_output=(
                completed_process.stdout
            ),
        )

    try:
        parsed_json = json.loads(
            output_text
        )

    except json.JSONDecodeError as exc:
        preview = output_text[:1000]

        raise AIReviewError(
            "Codex returned a response that was not "
            "valid JSON.\n\nResponse preview:\n"
            f"{preview}"
        ) from exc

    try:
        return AITaskAssessment.model_validate(
            parsed_json
        )

    except ValidationError as exc:
        raise AIReviewError(
            "Codex returned valid JSON, but the response "
            "did not match the required AI review schema.\n\n"
            f"Validation details:\n{exc}"
        ) from exc