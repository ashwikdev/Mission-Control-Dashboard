from __future__ import annotations

import json
import sys

from app.ai_review_models import AITaskAssessment


def main() -> int:
    schema = (
        AITaskAssessment.model_json_schema()
    )

    required_properties = {
        "task_summary",
        "rca",
        "corrective_action",
        "preventive_action",
        "overall_documentation_assessment",
        "confidence",
        "important_limitation",
    }

    available_properties = set(
        schema.get(
            "properties",
            {}
        ).keys()
    )

    missing_properties = (
        required_properties
        - available_properties
    )

    if missing_properties:
        print(
            "Schema validation failed."
        )
        print(
            "Missing properties:"
        )

        for property_name in sorted(
            missing_properties
        ):
            print(
                f"- {property_name}"
            )

        return 1

    print(
        "Codex AI review schema generated "
        "successfully."
    )

    print(
        json.dumps(
            schema,
            indent=2,
        )[:2000]
    )

    return 0


if __name__ == "__main__":
    sys.exit(
        main()
    )