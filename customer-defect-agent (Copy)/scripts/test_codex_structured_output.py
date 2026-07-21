from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from app.config import PROJECT_ROOT, get_settings


def main() -> int:
    print("Testing Codex structured output...")

    settings = get_settings()

    executable = shutil.which(
        settings.codex_command
    )

    if executable is None:
        print(
            "ERROR: Codex executable was not found."
        )
        return 1

    schema = {
        "type": "object",
        "properties": {
            "result": {
                "type": "string",
            },
            "success": {
                "type": "boolean",
            },
        },
        "required": [
            "result",
            "success",
        ],
        "additionalProperties": False,
    }

    with tempfile.TemporaryDirectory(
        prefix="codex_schema_test_"
    ) as temporary_directory:
        temporary_path = Path(
            temporary_directory
        )

        schema_path = (
            temporary_path
            / "schema.json"
        )

        output_path = (
            temporary_path
            / "last_message.json"
        )

        schema_path.write_text(
            json.dumps(
                schema,
                indent=2,
            ),
            encoding="utf-8",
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

        command.append("-")

        prompt = (
            "Return a JSON object matching the supplied "
            "schema. Set result to "
            "\"CODEX_STRUCTURED_OUTPUT_SUCCESSFUL\" "
            "and success to true."
        )

        print(
            f"Codex executable: {executable}"
        )

        print(
            "Model: "
            f"{settings.codex_model or 'Codex default'}"
        )

        print("Starting Codex...")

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
                "ERROR: Codex structured-output "
                "test timed out."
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

        if result.returncode != 0:
            print(
                "\nERROR: Codex structured-output "
                "execution failed."
            )
            return 1

        if not output_path.exists():
            print(
                "\nERROR: Codex did not create the "
                "last-message file."
            )
            return 1

        output_text = output_path.read_text(
            encoding="utf-8"
        ).strip()

        print("\nLAST MESSAGE:")
        print("-------------")
        print(output_text)

        try:
            parsed_output = json.loads(
                output_text
            )

        except json.JSONDecodeError as exc:
            print(
                "\nERROR: The final response was not "
                "valid JSON."
            )
            print(str(exc))
            return 1

        if (
            parsed_output.get("result")
            != "CODEX_STRUCTURED_OUTPUT_SUCCESSFUL"
        ):
            print(
                "\nERROR: Codex returned an unexpected "
                "result value."
            )
            return 1

        if parsed_output.get("success") is not True:
            print(
                "\nERROR: Codex did not return "
                "success=true."
            )
            return 1

    print(
        "\nCodex structured-output test successful."
    )

    return 0


if __name__ == "__main__":
    sys.exit(
        main()
    )