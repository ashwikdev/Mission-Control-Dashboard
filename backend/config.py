from __future__ import annotations

from pathlib import Path
from typing import Final

import secrets_local

APP_TITLE: Final = "CRD Control Center API"
APP_VERSION: Final = "4.0.0"
REPORTING_TIMEZONE: Final = str(
    getattr(secrets_local, "CLICKUP_TIMEZONE", "Asia/Kolkata")
)
DEFAULT_PAGE_SIZE: Final = 25
MAX_PAGE_SIZE: Final = int(getattr(secrets_local, "CRD_MAX_PAGE_SIZE", 100))

PROJECT_ROOT: Final = Path(__file__).resolve().parent.parent
DEFAULT_SYNC_SCRIPT: Final = PROJECT_ROOT / "etl" / "CRD.py"
SYNC_SCRIPT: Final = Path(
    getattr(secrets_local, "CRD_SYNC_SCRIPT", DEFAULT_SYNC_SCRIPT)
).expanduser().resolve()
REFRESH_ENABLED: Final = bool(
    getattr(secrets_local, "CRD_REFRESH_ENABLED", True)
)
REFRESH_TIMEOUT_SECONDS: Final = int(
    getattr(secrets_local, "CRD_REFRESH_TIMEOUT_SECONDS", 1800)
)

AI_ENABLED: Final = bool(getattr(secrets_local, "CRD_AI_ENABLED", False))
AI_DB_HOST: Final = str(getattr(secrets_local, "AI_POSTGRES_HOST", secrets_local.POSTGRES_HOST))
AI_DB_PORT: Final = int(getattr(secrets_local, "AI_POSTGRES_PORT", secrets_local.POSTGRES_PORT))
AI_DB_NAME: Final = str(getattr(secrets_local, "AI_POSTGRES_DB", "crd_ai"))
AI_DB_USER: Final = str(getattr(secrets_local, "AI_POSTGRES_USER", secrets_local.POSTGRES_USER))
AI_DB_PASSWORD: Final = str(getattr(secrets_local, "AI_POSTGRES_PASSWORD", secrets_local.POSTGRES_PASSWORD))
AI_DB_CONNECT_TIMEOUT: Final = int(getattr(secrets_local, "AI_POSTGRES_CONNECT_TIMEOUT", 3))

CLICKUP_TOKEN: Final = str(
    getattr(
        secrets_local,
        "CLICKUP_TOKEN",
        getattr(secrets_local, "CLICKUP_API_TOKEN", ""),
    )
).strip()
CLICKUP_REQUEST_TIMEOUT_SECONDS: Final = int(
    getattr(secrets_local, "CLICKUP_REQUEST_TIMEOUT_SECONDS", 45)
)
CLICKUP_MAX_RETRIES: Final = int(
    getattr(secrets_local, "CLICKUP_MAX_RETRIES", 4)
)

KNOWN_FIELD_IDS: Final = {
    "issue_type": str(
        getattr(
            secrets_local,
            "CLICKUP_ISSUE_TYPE_FIELD_ID",
            "76fbcbde-d674-45ec-9ac8-b97909995ea9",
        )
    ),
    "rca": str(
        getattr(
            secrets_local,
            "CLICKUP_RCA_FIELD_ID",
            "ae3c7beb-b9db-4236-a8eb-2334562eb89c",
        )
    ),
    "ca": str(
        getattr(
            secrets_local,
            "CLICKUP_CA_FIELD_ID",
            "41fbd0c8-6efa-41c1-acde-c3dd3cdb1498",
        )
    ),
    "pa": str(
        getattr(
            secrets_local,
            "CLICKUP_PA_FIELD_ID",
            "2629e4a5-26b4-422b-84e4-40aaf111edaf",
        )
    ),
}

KNOWN_FIELD_NAMES: Final = {
    "issue_type": str(
        getattr(secrets_local, "CLICKUP_ISSUE_TYPE_FIELD_NAME", "Issue Type - Web")
    ),
    "rca": str(getattr(secrets_local, "CLICKUP_RCA_FIELD_NAME", "RCA")),
    "ca": str(getattr(secrets_local, "CLICKUP_CA_FIELD_NAME", "CA")),
    "pa": str(getattr(secrets_local, "CLICKUP_PA_FIELD_NAME", "PA")),
}

PRODUCTION_OPTION_ID: Final = str(
    getattr(
        secrets_local,
        "CLICKUP_PROD_OPTION_ID",
        "824ebadf-4232-4dc7-b85f-87557b75e126",
    )
)
PRODUCTION_OPTION_NAME: Final = str(
    getattr(secrets_local, "CLICKUP_PROD_OPTION_NAME", "External Bug - Prod")
)
UAT_OPTION_ID: Final = str(
    getattr(
        secrets_local,
        "CLICKUP_UAT_OPTION_ID",
        "69dca4b8-1b42-4573-9b0b-1b4a203bc073",
    )
)
UAT_OPTION_NAME: Final = str(
    getattr(secrets_local, "CLICKUP_UAT_OPTION_NAME", "External Bug - UAT")
)

CORS_ORIGINS: Final = list(
    getattr(
        secrets_local,
        "CRD_CORS_ORIGINS",
        ["http://localhost:5173", "http://127.0.0.1:5173"],
    )
)
