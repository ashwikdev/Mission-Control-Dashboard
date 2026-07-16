"""Local-only configuration for CRD_3.2.py.

Copy this file to ``secrets_local.py`` and keep it out of Git.
"""

# Required ClickUp connection settings.
CLICKUP_TOKEN = "replace-with-local-clickup-token"
CLICKUP_SPACE_ID = "replace-with-space-id"
CLICKUP_SPACE_NAME = "NVT Groups"

# Stable Web issue field IDs. These defaults are already built into CRD_3.2.py,
# but keeping them here makes the local configuration explicit and editable.
CLICKUP_ISSUE_TYPE_FIELD_ID = "76fbcbde-d674-45ec-9ac8-b97909995ea9"
CLICKUP_ISSUE_TYPE_FIELD_NAME = "Issue Type - Web"
CLICKUP_PROD_OPTION_ID = "824ebadf-4232-4dc7-b85f-87557b75e126"
CLICKUP_PROD_OPTION_NAME = "External Bug - Prod"
CLICKUP_UAT_OPTION_ID = "69dca4b8-1b42-4573-9b0b-1b4a203bc073"
CLICKUP_UAT_OPTION_NAME = "External Bug - UAT"

# RCA / CA / PA field IDs.
CLICKUP_RCA_FIELD_ID = "ae3c7beb-b9db-4236-a8eb-2334562eb89c"
CLICKUP_RCA_FIELD_NAME = "RCA"
CLICKUP_CA_FIELD_ID = "41fbd0c8-6efa-41c1-acde-c3dd3cdb1498"
CLICKUP_CA_FIELD_NAME = "CA"
CLICKUP_PA_FIELD_ID = "2629e4a5-26b4-422b-84e4-40aaf111edaf"
CLICKUP_PA_FIELD_NAME = "PA"

# Component is retained for diagnostics. The value below is correct. The script
# also treats "Customer-Reported Defects" as equivalent by ignoring punctuation
# and spaces during comparison.
CLICKUP_COMPONENT_FIELD_NAME = "Component"
CLICKUP_CRD_COMPONENT_VALUE = "Customer - Reported Defects"

# Recommended: False. Issue Type - Web already defines Prod/UAT Web issues.
# Change to True only when the business rule must be the intersection of:
#   Issue Type - Web = Prod/UAT
#   AND Component = Customer - Reported Defects
CLICKUP_REQUIRE_CRD_COMPONENT = False

# API/extraction behavior.
CLICKUP_FILTER_MODE = "split"  # safest complete Prod/UAT extraction
CRD_INCLUDE_SUBTASKS = True    # store them; backend KPIs exclude by default
CRD_ALLOW_EMPTY_SYNC = False   # protects existing data after a bad filter
CLICKUP_TIMEZONE = "Asia/Kolkata"

# Local PostgreSQL settings.
POSTGRES_HOST = "localhost"
POSTGRES_PORT = 5432
POSTGRES_DB = "crd_dashboard"
POSTGRES_USER = "crd_app"
POSTGRES_PASSWORD = "replace-with-local-postgres-password"

# Output switches.
CRD_WRITE_TO_POSTGRES = True
CRD_WRITE_JSON_SNAPSHOT = True
CRD_JSON_OUTPUT_FILE = "clickup_web_issues_report.json"

# Logging.
CRD_LOG_LEVEL = "INFO"
CRD_LOG_FILE = "crd_sync.log"
