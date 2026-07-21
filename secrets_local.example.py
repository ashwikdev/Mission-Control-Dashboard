"""Local-only Version 4 configuration.

Copy this file to ``secrets_local.py`` and keep the real file out of Git.
Version 4 project scopes and field mappings are stored in PostgreSQL, so a
single global CLICKUP_SPACE_ID is no longer required by the runtime.
"""

# Backend-only ClickUp connection.
CLICKUP_TOKEN = ""
CLICKUP_API_TOKEN = ""  # optional compatibility alias
TEAM_ID = "43231889"    # optional workspace fallback
CLICKUP_REQUEST_TIMEOUT_SECONDS = 45
CLICKUP_MAX_RETRIES = 4

# Known IDs are preferred when inherited by a new scope. The onboarding audit
# falls back to exact normalized names when a List uses different IDs.
CLICKUP_ISSUE_TYPE_FIELD_ID = "76fbcbde-d674-45ec-9ac8-b97909995ea9"
CLICKUP_ISSUE_TYPE_FIELD_NAME = "Issue Type - Web"
CLICKUP_PROD_OPTION_ID = "824ebadf-4232-4dc7-b85f-87557b75e126"
CLICKUP_PROD_OPTION_NAME = "External Bug - Prod"
CLICKUP_UAT_OPTION_ID = "69dca4b8-1b42-4573-9b0b-1b4a203bc073"
CLICKUP_UAT_OPTION_NAME = "External Bug - UAT"
CLICKUP_RCA_FIELD_ID = "ae3c7beb-b9db-4236-a8eb-2334562eb89c"
CLICKUP_RCA_FIELD_NAME = "RCA"
CLICKUP_CA_FIELD_ID = "41fbd0c8-6efa-41c1-acde-c3dd3cdb1498"
CLICKUP_CA_FIELD_NAME = "CA"
CLICKUP_PA_FIELD_ID = "2629e4a5-26b4-422b-84e4-40aaf111edaf"
CLICKUP_PA_FIELD_NAME = "PA"

# PostgreSQL.
POSTGRES_HOST = "localhost"
POSTGRES_PORT = 5432
POSTGRES_DB = "crd_dashboard"
POSTGRES_USER = "crd_app"
POSTGRES_PASSWORD = ""

# Separate AI-result PostgreSQL database. The agent never receives ClickUp credentials.
CRD_AI_ENABLED = True
AI_POSTGRES_HOST = "localhost"
AI_POSTGRES_PORT = 5432
AI_POSTGRES_DB = "crd_ai"
AI_POSTGRES_USER = "crd_ai_app"
AI_POSTGRES_PASSWORD = ""
AI_POSTGRES_CONNECT_TIMEOUT = 3

# Read-only Codex agent execution.
CODEX_COMMAND = "codex"
CODEX_MODEL = ""
CODEX_REVIEW_TIMEOUT = 300
CODEX_SANDBOX = "read-only"
AI_PROMPT_VERSION = "1"
AI_RUBRIC_VERSION = "1"

# Sync and API behavior.
CLICKUP_TIMEZONE = "Asia/Kolkata"
CRD_INCLUDE_SUBTASKS = True
CRD_ALLOW_EMPTY_SYNC = False
CRD_WRITE_JSON_SNAPSHOT = True
CRD_JSON_OUTPUT_DIR = "snapshots"
CRD_REFRESH_ENABLED = True
CRD_REFRESH_TIMEOUT_SECONDS = 1800
CRD_MAX_PAGE_SIZE = 100
CRD_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
CRD_LOG_LEVEL = "INFO"
