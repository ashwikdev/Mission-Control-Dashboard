from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from app.config import PROJECT_ROOT, get_settings


EXPECTED_RESPONSE = (
    "CODEX_CONNECTION_SUCCESSFUL"
)


def main() -> int:
    print(
        "Testing Codex CLI connection..."
    )

    try:
        settings = get_settings()

    except RuntimeError as exc:
        print(
            f"Configuration error: {exc}"
        )
        return 1

    executable = shutil.which(
        settings.codex_command
    )

    if executable is None:
        print(
            "Codex CLI was not found in PATH."
        )
        print(
            "Run 'which codex' in this terminal."
        )
        return 1

    print(
        f"Codex executable: {executable}"
    )

    print(
        f"Sandbox mode: {settings.codex_sandbox}"
    )

    print(
        "Model: "
        f"{settings.codex_model or 'Codex default'}"
    )

    with tempfile.TemporaryDirectory(
        prefix="codex_connection_test_"
    ) as temporary_directory:
        output_path = (
            Path(temporary_directory)
            / "last_message.txt"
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
            "Return exactly the following text and "
            "nothing else:\n"
            f"{EXPECTED_RESPONSE}"
        )

        print(
            "Starting Codex..."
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
                "Codex connection test timed out."
            )
            return 1

        except OSError as exc:
            print(
                "Codex could not be started:"
            )
            print(
                str(exc)
            )
            return 1

        print(
            f"Codex exit code: {result.returncode}"
        )

        if result.returncode != 0:
            print(
                "Codex returned an error."
            )

            if result.stderr.strip():
                print(
                    "\nStandard error:"
                )
                print(
                    result.stderr.strip()
                )

            if result.stdout.strip():
                print(
                    "\nStandard output:"
                )
                print(
                    result.stdout.strip()
                )

            return 1

        if not output_path.is_file():
            print(
                "Codex finished, but the output file "
                "was not created."
            )
            return 1

        final_response = (
            output_path
            .read_text(
                encoding="utf-8"
            )
            .strip()
        )

        print(
            "Codex final response:"
        )
        print(
            final_response
        )

        if EXPECTED_RESPONSE not in final_response:
            print(
                "Codex ran successfully, but the expected "
                "test response was not returned."
            )
            return 1

    print(
        "Codex CLI connection successful."
    )

    return 0


if __name__ == "__main__":
    sys.exit(
        main()
    )