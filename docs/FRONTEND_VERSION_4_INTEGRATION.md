# CRD Control Center Version 4 — Frontend Integration

## 1. Architecture

```text
React / Vite frontend
        ↓ HTTP JSON
FastAPI backend
        ↓ parameterized SQL
PostgreSQL
        ↑ project-scoped ETL
ClickUp API
```

The frontend must communicate only with FastAPI. It must not call ClickUp, PostgreSQL, `secrets_local.py`, or the ETL process directly.

## 2. Repository structure

```text
MissionControlPhase_3/
├── frontend/
├── backend/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── errors.py
│   ├── clickup_service.py
│   └── sync_service.py
├── etl/
│   ├── __init__.py
│   └── CRD.py
├── sql/
│   ├── migrations/004_multi_project.sql
│   └── verify_v4.sql
├── tests/
├── secrets_local.py
└── requirements.txt
```

Run FastAPI from the repository root:

```bash
uvicorn backend.main:app --reload
```

Development API base URL:

```text
http://127.0.0.1:8000/api
```

## 3. Project onboarding flow

The Add Project dialog submits only the ClickUp object ID:

```http
POST /api/projects
Content-Type: application/json

{
  "clickup_id": "90161216234"
}
```

The backend detects whether the ID is a Space, Folder, or List, discovers Lists and field mappings, creates a project UUID, and starts the initial sync.

Example response:

```json
{
  "project": {
    "project_id": "8a53f4d4-8431-4b74-9fd7-a963858a4e09",
    "clickup_id": "90161216234",
    "name": "NVT Groups",
    "scope_type": "space",
    "status": "initial_sync",
    "warnings": []
  },
  "sync": {
    "project_id": "8a53f4d4-8431-4b74-9fd7-a963858a4e09",
    "state": "running",
    "started_at": "2026-07-16T00:00:00+00:00"
  }
}
```

After creation:

1. Add the returned project to the sidebar immediately.
2. Show a syncing indicator.
3. Poll `GET /api/projects/{project_id}/refresh/status`.
4. When the state becomes `success` or `partial`, invalidate project, portfolio, metrics, and issue queries.
5. Show warnings when the project status is `warning`.

## 4. Required endpoints

| Purpose | Request |
|---|---|
| Health | `GET /api/health` |
| App metadata | `GET /api/meta` |
| Project sidebar | `GET /api/projects` |
| Add project | `POST /api/projects` |
| Project detail | `GET /api/projects/{project_id}` |
| Delete local project | `DELETE /api/projects/{project_id}` |
| Portfolio cards | `GET /api/projects/metrics?from=...&to=...` |
| Selected project metrics | `GET /api/metrics?project_id=...&from=...&to=...` |
| Issue cards | `GET /api/issues?project_id=...` |
| Issue detail | `GET /api/issues/{task_id}?project_id=...` |
| Refresh project | `POST /api/projects/{project_id}/refresh` |
| Refresh status | `GET /api/projects/{project_id}/refresh/status` |

The old `/api/refresh` routes remain only as compatibility aliases when exactly one project is active. New frontend code should use project-specific routes.

## 5. Portfolio overview

When no project is selected, request:

```http
GET /api/projects/metrics?from=2026-07-01&to=2026-08-01
```

`to` is exclusive. The response always contains a `projects` array. Each project always has both `production` and `uat` objects, including zero values.

Use `project_id` as the React key and navigation identity. Do not use the ClickUp ID or display name as the local identity.

## 6. Selected project metrics

```http
GET /api/metrics
  ?project_id={project_id}
  &from=2026-07-01
  &to=2026-08-01
```

Stable fields:

```text
metrics.production.count
metrics.production.rca.present
metrics.production.rca.total
metrics.production.ca.present
metrics.production.ca.total
metrics.production.pa.present
metrics.production.pa.total
metrics.uat.*
```

## 7. Issue list

```http
GET /api/issues
  ?project_id={project_id}
  &environment=production
  &from=2026-07-01
  &to=2026-08-01
  &page=1
  &page_size=25
  &sort=-created_at
```

Supported filters:

```text
project_id
from
to
environment=production|uat
status
rca=present|missing
ca=present|missing
pa=present|missing
completion=complete|incomplete
search
folder_id
list_id
include_subtasks=true|false
sort=-created_at|created_at|status|completeness|title
page
page_size
```

The response always includes:

```text
items[]
pagination
applied_filters
```

Full RCA/CA/PA text is intentionally excluded from issue-list records.

## 8. Issue detail

```http
GET /api/issues/{task_id}?project_id={project_id}
```

Always supply `project_id`. The same ClickUp task may intentionally exist under more than one onboarded reporting scope.

Missing action values are returned as:

```json
{
  "present": false,
  "value": null
}
```

Render these as **Not provided in ClickUp**, not an empty panel.

## 9. Delete project

```http
DELETE /api/projects/{project_id}
```

A successful response is `204 No Content`.

Deletion removes only local dashboard data. It does not modify ClickUp. Ask for confirmation in the UI and explain this clearly.

If synchronization is running, the backend returns `409 PROJECT_DELETE_BLOCKED`.

## 10. Error contract

```json
{
  "error": {
    "code": "PROJECT_ALREADY_EXISTS",
    "message": "This ClickUp project has already been added.",
    "details": null
  }
}
```

Use `error.message` for the user-facing message and `error.code` for behavior. Do not parse free-text backend exceptions.

Important codes:

```text
INVALID_CLICKUP_ID
CLICKUP_ITEM_NOT_FOUND
CLICKUP_ACCESS_DENIED
CLICKUP_UNAVAILABLE
PROJECT_ALREADY_EXISTS
PROJECT_NOT_FOUND
PROJECT_SYNC_RUNNING
PROJECT_DELETE_BLOCKED
NO_LISTS_FOUND
REQUIRED_FIELDS_NOT_FOUND
INVALID_DATE_RANGE
INVALID_FILTER_VALUE
DATABASE_UNAVAILABLE
INTERNAL_ERROR
```

## 11. Safe frontend defaults

Never assume nested data exists while a query is loading. Recommended defaults:

```ts
const projects = projectsQuery.data?.items ?? [];
const portfolio = portfolioQuery.data?.projects ?? [];
const warnings = metaQuery.data?.warnings ?? [];
const range = metaQuery.data?.available_date_range ?? {
  from: null,
  to: null,
};
```

The backend returns stable keys, but the frontend must still protect the initial loading state before data exists.

## 12. React Query key guidance

```ts
['meta']
['projects']
['project', projectId]
['portfolio-metrics', from, to]
['metrics', projectId, from, to, includeSubtasks]
['issues', projectId, filters]
['issue', projectId, taskId]
['refresh-status', projectId]
```

After project refresh succeeds or completes partially, invalidate:

```text
projects
project detail
portfolio metrics
selected metrics
issues
issue details
meta
```

## 13. Date rules

```text
Timezone: Asia/Kolkata
Date basis: issue created_at
from: inclusive
to: exclusive
Week start: Monday 00:00 IST
Month end: first day of next month 00:00 IST
```

For July 2026:

```text
from=2026-07-01
to=2026-08-01
```
