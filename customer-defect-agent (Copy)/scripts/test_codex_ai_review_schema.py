from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from app.ai_review_models import (
    AITaskAssessment,
)
from app.config import (
    PROJECT_ROOT,
    get_settings,
)


def find_object_schemas(
    value: Any,
    path: str = "$",
) -> list[tuple[str, dict[str, Any]]]:
    results: list[
        tuple[str, dict[str, Any]]
    ] = []

    if isinstance(value, dict):
        if value.get("type") == "object":
            results.append(
                (
                    path,
                    value,
                )
            )

        for key, child in value.items():
            results.extend(
                find_object_schemas(
                    child,
                    f"{path}.{key}",
                )
            )

    elif isinstance(value, list):
        for index, child in enumerate(value):
            results.extend(
                find_object_schemas(
                    child,
                    f"{path}[{index}]",
                )
            )

    return results


def main() -> int:
    print(
        "Testing the real AI review schema..."
    )

    settings = get_settings()

    executable = shutil.which(
        settings.codex_command
    )

    if executable is None:
        print(
            "ERROR: Codex executable was not found."
        )
        return 1

    schema = (
        AITaskAssessment.model_json_schema()
    )

    schema_file = (
        PROJECT_ROOT
        / "codex_ai_review_schema_debug.json"
    )

    schema_file.write_text(
        json.dumps(
            schema,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(
        "Saved generated schema to:"
    )
    print(schema_file)

    object_schemas = find_object_schemas(
        schema
    )

    invalid_objects: list[str] = []

    for path, object_schema in object_schemas:
        additional_properties = (
            object_schema.get(
                "additionalProperties"
            )
        )

        if additional_properties is not False:
            invalid_objects.append(path)

    print(
        "\nObject schemas found: "
        f"{len(object_schemas)}"
    )

    print(
        "Objects without "
        "additionalProperties=false: "
        f"{len(invalid_objects)}"
    )

    for invalid_path in invalid_objects:
        print(
            f"- {invalid_path}"
        )

    with tempfile.TemporaryDirectory(
        prefix="codex_real_schema_test_"
    ) as temporary_directory:
        output_path = (
            Path(temporary_directory)
            / "last_message.json"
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
            str(schema_file),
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

        command.append("-")

        prompt = """
Return a minimal JSON object that exactly matches the
supplied schema.

This is only a schema compatibility test.

Use neutral placeholder text. Use score 0 where a score
is required. Use "missing" where an allowed rating is
required. Use "not_performed" for technical validation
statuses. Do not include Markdown.
""".strip()

        print(
            "\nStarting real-schema Codex test..."
        )

        try:
            result = subprocess.run(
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

        except subprocess.TimeoutExpired:
            print(
                "ERROR: Codex timed out."
            )
            return 1

        except OSError as exc:
            print(
                "ERROR: Codex could not be started."
            )
            print(str(exc))
            return 1

        print(
            f"Codex exit code: {result.returncode}"
        )

        if result.stdout.strip():
            print("\nFULL STANDARD OUTPUT:")
            print("---------------------")
            print(result.stdout.strip())

        if result.stderr.strip():
            print("\nFULL STANDARD ERROR:")
            print("--------------------")
            print(result.stderr.strip())

        if output_path.exists():
            print("\nLAST MESSAGE:")
            print("-------------")

            print(
                output_path.read_text(
                    encoding="utf-8"
                ).strip()
            )

        if result.returncode != 0:
            print(
                "\nThe real AI review schema was "
                "rejected or the request failed."
            )
            return 1

    print(
        "\nThe real AI review schema is "
        "compatible with Codex."
    )

    return 0


if __name__ == "__main__":
    sys.exit(
        main()
    )