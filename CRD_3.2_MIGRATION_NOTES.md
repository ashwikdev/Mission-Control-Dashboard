# CRD 3.2 migration notes

## What changed

`CRD_3.1.py` scanned every task and then required:

```text
Component = Customer - Reported Defects
```

The working Web-issues extractor instead defines the dashboard dataset with the
stable ClickUp field and option IDs:

```text
Issue Type - Web = External Bug - Prod
OR
Issue Type - Web = External Bug - UAT
```

`CRD_3.2.py` now uses that field as the primary filter and uses separate Prod
and UAT API requests by default. This avoids downloading all workspace tasks and
prevents the Component display value from producing an empty result.

The Component setting remains correct:

```python
CLICKUP_CRD_COMPONENT_VALUE = "Customer - Reported Defects"
```

It is diagnostic-only by default:

```python
CLICKUP_REQUIRE_CRD_COMPONENT = False
```

The comparison ignores case, spaces, and punctuation. Therefore these are
considered equivalent:

```text
Customer - Reported Defects
Customer-Reported Defects
```

After a successful run, the log reports component match, mismatch, and missing
counts. If the business rule truly requires both fields, change the setting to
`True` after reviewing those counts.

## Replace the local script

From the local project directory:

```bash
cp CRD_3.1.py CRD_3.1.backup.py
cp ~/Downloads/CRD_3.2.py ./CRD_3.2.py
```

Use the actual download path on your machine.

## Minimal `secrets_local.py` changes

Keep the existing ClickUp and PostgreSQL credentials. Add or update:

```python
CLICKUP_COMPONENT_FIELD_NAME = "Component"
CLICKUP_CRD_COMPONENT_VALUE = "Customer - Reported Defects"
CLICKUP_REQUIRE_CRD_COMPONENT = False

CLICKUP_FILTER_MODE = "split"
CRD_INCLUDE_SUBTASKS = True
CRD_ALLOW_EMPTY_SYNC = False

CRD_WRITE_TO_POSTGRES = True
CRD_WRITE_JSON_SNAPSHOT = True
CRD_JSON_OUTPUT_FILE = "clickup_web_issues_report.json"
```

The stable field and option IDs are built into the script. They may also be
placed explicitly in `secrets_local.py` using the supplied example file.

## First run

```bash
source .venv/bin/activate
python CRD_3.2.py --quiet-details
```

The script automatically upgrades the existing PostgreSQL tables created by
3.1 using `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`.

Expected high-level log messages:

```text
Primary filter: Issue Type - Web = External Bug - Prod OR External Bug - UAT
Component check: Customer - Reported Defects (diagnostic-only)
Top-level dashboard issues: production=... uat=...
Component diagnostic: mode=diagnostic-only match=... mismatch=... missing=...
PostgreSQL sync complete: inserted=... updated=... unchanged=... deactivated=...
```

## Check PostgreSQL

```bash
psql -h localhost -U crd_app -d crd_dashboard
```

```sql
SELECT environment, COUNT(*)
FROM issues
WHERE is_reportable = TRUE
GROUP BY environment
ORDER BY environment;
```

```sql
SELECT component_matches_crd, COUNT(*)
FROM issues
WHERE is_reportable = TRUE
GROUP BY component_matches_crd
ORDER BY component_matches_crd;
```

```sql
SELECT
    custom_id,
    title,
    environment,
    raw_status,
    is_subtask,
    rca_present,
    ca_present,
    pa_present
FROM issues
WHERE is_reportable = TRUE
ORDER BY created_at DESC
LIMIT 20;
```

```sql
SELECT
    id,
    status,
    issues_found,
    production_issues_found,
    uat_issues_found,
    inserted_count,
    updated_count,
    unchanged_count,
    deactivated_count,
    component_match_count,
    component_mismatch_count,
    component_missing_count
FROM sync_runs
ORDER BY id DESC
LIMIT 5;
```

Exit with:

```sql
\q
```

## Subtask behavior

Matching subtasks are stored when `CRD_INCLUDE_SUBTASKS = True`. They have:

```text
is_subtask = true
parent_task_id = ClickUp parent ID
```

Dashboard KPI queries should use:

```sql
WHERE is_reportable = TRUE
  AND is_subtask = FALSE
```

The issue-list endpoint can expose an `include_subtasks=true` option without
rerunning the ClickUp synchronization.

## Empty-result protection

A zero-record result is treated as a failure by default. The previous JSON and
current reportable database records are preserved. This protects the dashboard
from an accidental field-ID or filter misconfiguration.

Only use this when a genuinely empty workspace is expected:

```bash
python CRD_3.2.py --allow-empty
```
