from __future__ import annotations

from app.config import get_settings


def display_value(
    label: str,
    value: object,
) -> None:
    print(
        f"{label}: "
        f"{value if value not in (None, '') else '[not set]'}"
    )


def main() -> None:
    settings = get_settings()

    print("Configuration loaded successfully.")
    print()

    display_value(
        "Codex command",
        settings.codex_command,
    )

    display_value(
        "Codex sandbox",
        settings.codex_sandbox,
    )

    display_value(
        "Codex model",
        settings.codex_model,
    )

    display_value(
        "Codex review timeout",
        settings.codex_review_timeout,
    )


if __name__ == "__main__":
    main()