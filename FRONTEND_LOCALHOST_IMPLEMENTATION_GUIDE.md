# CRD Dashboard — Frontend and Localhost Implementation Guide

## 1. Purpose

This document is the implementation contract for the Customer-Reported Defects dashboard. It explains what the frontend should build, what data it should request, how filters work, how the detail drawer works, and where the data comes from.

The frontend must **not** call ClickUp directly and must **not** read the PostgreSQL database directly.

```text
ClickUp API
    ↓
CRD.py synchronization and ETL
    ↓
PostgreSQL
    ↓
FastAPI backend on localhost
    ↓
REST endpoints
    ↓
React/Vite frontend on localhost
```

During the transition, `CRD.py` can also create an atomic JSON snapshot for debugging. PostgreSQL is the application data source once database writing is enabled.

---

## 2. Localhost services

Recommended local ports:

| Service | Address |
|---|---|
| React/Vite frontend | `http://localhost:5173` |
| FastAPI backend | `http://localhost:8000` |
| FastAPI API documentation | `http://localhost:8000/docs` |
| PostgreSQL | `localhost:5432` |

The frontend should keep the backend base URL in one configuration value:

```env
VITE_API_BASE_URL=http://localhost:8000/api
```

Example API helper:

```ts
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api";
```

FastAPI must allow the local frontend origin through CORS:

```python
allow_origins=["http://localhost:5173"]
```

---

## 3. Data ownership

### `CRD.py`

Responsible for:

- Retrieving Lists, folders, tasks, subtasks, custom fields, dates, and statuses from ClickUp.
- Identifying Customer-Reported Defects.
- Classifying Production, UAT, or unknown environment.
- Preserving all observed List/folder locations.
- Calculating RCA/CA/PA presence.
- Upserting current records into PostgreSQL.
- Adding historical snapshots only when relevant issue state changes.
- Recording synchronization results in `sync_runs`.
- Optionally writing a JSON snapshot for debugging.

### PostgreSQL

Responsible for:

- Current issue state in `issues`.
- Multiple ClickUp locations in `issue_locations`.
- Synchronization audit data in `sync_runs`.
- Historical state in `issue_snapshots`.

### FastAPI

Responsible for:

- Reading PostgreSQL.
- Applying filters and pagination.
- Calculating weekly metrics.
- Returning stable frontend response objects.
- Starting an explicit refresh when requested.
- Never exposing ClickUp or PostgreSQL credentials.

### Frontend

Responsible for:

- Rendering overview metrics.
- Managing URL-based filter state.
- Rendering issue cards.
- Opening and closing the detail drawer.
- Showing loading, empty, stale, and error states.
- Calling only the FastAPI REST API.

---

## 4. Initial screens

The first usable version needs three UI areas:

1. Weekly overview
2. Filtered issue list
3. Issue detail drawer

A separate issue detail route can be added later, but the drawer should be implemented now.

---

## 5. Weekly overview

The default period is the current Monday-to-Sunday week in `Asia/Kolkata`.

```text
Start: Monday 00:00 IST, inclusive
End: next Monday 00:00 IST, exclusive
Date basis: ClickUp task creation date
```

The overview should show cards for:

- Production
- UAT
- Unknown environment, only when unknown records exist

Each environment card displays:

```text
Production Issues
12

RCA  8 / 12
CA   7 / 12
PA   5 / 12
```

Clicking an environment card navigates to the filtered issue list while retaining the selected week:

```text
/issues?environment=production&from=2026-07-13&to=2026-07-20
```

The `to` date is exclusive.

---

## 6. Basic filters required now

Implement these first:

| Filter | Values |
|---|---|
| Week | This week, last week, previous week, next week, custom range |
| Environment | All, Production, UAT, Unknown |
| Status | Any status returned by `/api/meta` |
| RCA | Any, present, missing |
| CA | Any, present, missing |
| PA | Any, present, missing |
| Search | Title or custom ID |
| Subtasks | Exclude by default; optional include toggle |
| Sort | Newest, oldest, status, completeness |

Useful quick filters:

```text
Missing any action
All RCA/CA/PA complete
Open issues
Closed issues
```

All filter state should be stored in the URL. This supports browser back/forward navigation and shareable views.

Example:

```text
/issues?environment=production&from=2026-07-13&to=2026-07-20&status=in-progress&rca=missing&include_subtasks=false&sort=-created_at&page=1
```

Changing a filter must call FastAPI and query PostgreSQL. It must not run `CRD.py` or contact ClickUp.

---

## 7. Issue card

The list endpoint should return card-ready fields.

Required fields:

```text
issue.task_id
issue.title
issue.custom_id
issue.environment
issue.status
issue.location
issue.rca.present
issue.ca.present
issue.pa.present
issue.date_created_utc
issue.is_subtask
issue.parent_task_id
```

Example display:

```text
Checkout button not responding
WEB-102
Web Platform / Sprint 18

Production                     In Progress
R ✓          C ✓          P ✗
Created Jul 14, 2026
```

Location display rule:

```text
folder_name / list_name
```

For folderless Lists:

```text
Space root / Backlog
```

Use both text/symbol and color for RCA/CA/PA indicators. Do not rely on color alone.

Suggested accessible labels:

```text
Root Cause Analysis present
Corrective Action present
Preventive Action missing
```

A subtask should show a small `Subtask` badge. Subtasks are excluded from headline KPI totals by default.

---

## 8. Issue detail drawer

Clicking any issue card opens a right-side drawer.

Desktop behavior:

- Drawer width: approximately `520px` to `640px`.
- Page content remains visible behind it.
- Escape closes the drawer.
- Clicking the backdrop closes the drawer.
- Focus must be trapped inside the drawer.
- Focus returns to the clicked card when closed.

Mobile behavior:

- Drawer becomes a full-screen sheet.
- Sticky header with Close and Open in ClickUp actions.

Drawer data comes from:

```http
GET /api/issues/{task_id}
```

The drawer uses:

```text
issue.title
issue.custom_id
issue.environment
issue.status
issue.url
issue.location
issue.rca.present
issue.rca.value
issue.ca.present
issue.ca.value
issue.pa.present
issue.pa.value
issue.date_created_utc
issue.date_updated_utc
issue.date_closed_utc
issue.is_subtask
issue.parent
issue.subtasks
issue.locations
```

Recommended drawer order:

```text
Title
Custom ID
Environment and status badges
Primary location
R/C/P indicators
Open in ClickUp button
Parent or subtask relationship
Root Cause Analysis
Corrective Action
Preventive Action
Created date
Updated date
Closed date
All observed locations
```

Missing field rules:

```text
RCA/CA/PA missing  → “Not provided in ClickUp.”
Updated date null  → “Not available.”
Closed date null   → “Not closed.”
Parent null        → hide parent section
Subtasks empty     → hide subtasks section
```

The frontend must use the `present` Boolean. It should not independently decide whether text is blank.

---

## 9. Recommended FastAPI contract

### Health

```http
GET /api/health
```

Example:

```json
{
  "status": "ok",
  "database": "connected"
}
```

### Metadata and filter catalogs

```http
GET /api/meta
```

Example:

```json
{
  "last_successful_sync": "2026-07-14T08:30:00+00:00",
  "timezone": "Asia/Kolkata",
  "week_starts_on": "monday",
  "statuses": ["to do", "in progress", "done"],
  "environments": ["production", "uat", "unknown"],
  "locations": [
    {
      "folder_id": "100",
      "folder_name": "Web Platform",
      "list_id": "200",
      "list_name": "Sprint 18"
    }
  ]
}
```

### Weekly metrics

```http
GET /api/metrics?from=2026-07-13&to=2026-07-20&include_subtasks=false
```

Example:

```json
{
  "period": {
    "from": "2026-07-13T00:00:00+05:30",
    "to": "2026-07-20T00:00:00+05:30",
    "timezone": "Asia/Kolkata",
    "basis": "created_at",
    "label": "Jul 13 – Jul 19, 2026"
  },
  "metrics": {
    "production": {
      "count": 12,
      "rca": {"present": 8, "missing": 4, "total": 12},
      "ca": {"present": 7, "missing": 5, "total": 12},
      "pa": {"present": 5, "missing": 7, "total": 12},
      "all_three_present": 4
    },
    "uat": {
      "count": 18,
      "rca": {"present": 13, "missing": 5, "total": 18},
      "ca": {"present": 12, "missing": 6, "total": 18},
      "pa": {"present": 10, "missing": 8, "total": 18},
      "all_three_present": 9
    }
  },
  "last_refreshed_at": "2026-07-14T08:30:00+00:00"
}
```

### Issue list

```http
GET /api/issues
```

Supported query parameters:

```text
from
to
environment
status
rca
ca
pa
completion
search
folder_id
list_id
include_subtasks
sort
page
page_size
```

Example response:

```json
{
  "items": [
    {
      "task_id": "86d1example",
      "custom_id": "WEB-102",
      "title": "Checkout button not responding",
      "environment": "production",
      "status": "in progress",
      "location": {
        "folder_id": "100",
        "folder_name": "Web Platform",
        "list_id": "200",
        "list_name": "Sprint 18"
      },
      "date_created_utc": "2026-07-14T05:00:00+00:00",
      "is_subtask": false,
      "parent_task_id": null,
      "rca": {"present": true},
      "ca": {"present": true},
      "pa": {"present": false}
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 25,
    "total_items": 12,
    "total_pages": 1
  },
  "applied_filters": {
    "environment": "production",
    "include_subtasks": false
  }
}
```

The list response should not return large RCA/CA/PA text unless the backend intentionally chooses a single-response prototype. The detail endpoint is preferred for drawer content.

### Issue detail

```http
GET /api/issues/{task_id}
```

Example:

```json
{
  "task_id": "86d1example",
  "custom_id": "WEB-102",
  "title": "Checkout button not responding",
  "url": "https://app.clickup.com/t/86d1example",
  "environment": "production",
  "status": "in progress",
  "location": {
    "folder_name": "Web Platform",
    "list_name": "Sprint 18"
  },
  "locations": [],
  "date_created_utc": "2026-07-14T05:00:00+00:00",
  "date_updated_utc": "2026-07-14T08:00:00+00:00",
  "date_closed_utc": null,
  "is_subtask": false,
  "parent": null,
  "subtasks": [],
  "rca": {
    "present": true,
    "value": "The request timed out."
  },
  "ca": {
    "present": true,
    "value": "Retry handling was added."
  },
  "pa": {
    "present": false,
    "value": null
  }
}
```

### Refresh

```http
POST /api/refresh
GET  /api/refresh/status
```

The backend runs a fixed local command such as:

```text
python CRD.py
```

The browser must never submit a shell command or script path.

While refresh is running:

- Disable Refresh.
- Show progress state.
- Continue displaying the last successful database data.
- Reload metrics and the issue list when refresh succeeds.

---

## 10. Database queries behind the API

The frontend does not execute these queries. They document how the API obtains data.

### Weekly overview

```sql
SELECT
    environment,
    COUNT(*) AS issue_count,
    COUNT(*) FILTER (WHERE rca_present) AS rca_present,
    COUNT(*) FILTER (WHERE ca_present) AS ca_present,
    COUNT(*) FILTER (WHERE pa_present) AS pa_present,
    COUNT(*) FILTER (
        WHERE rca_present AND ca_present AND pa_present
    ) AS all_three_present
FROM issues
WHERE created_at >= :start_utc
  AND created_at < :end_utc
  AND is_reportable = TRUE
  AND (:include_subtasks OR is_subtask = FALSE)
GROUP BY environment;
```

FastAPI converts the requested IST boundaries to UTC before running the query.

### Filtered issue list

```sql
SELECT *
FROM issues
WHERE created_at >= :start_utc
  AND created_at < :end_utc
  AND (:environment IS NULL OR environment = :environment)
  AND (:status IS NULL OR raw_status = :status)
  AND (:rca IS NULL OR rca_present = :rca)
  AND (:ca IS NULL OR ca_present = :ca)
  AND (:pa IS NULL OR pa_present = :pa)
  AND (:include_subtasks OR is_subtask = FALSE)
  AND (
      :search IS NULL
      OR title ILIKE '%' || :search || '%'
      OR custom_id ILIKE '%' || :search || '%'
  )
ORDER BY created_at DESC
LIMIT :page_size OFFSET :offset;
```

### Parent and subtasks

```sql
SELECT * FROM issues WHERE task_id = :task_id;
SELECT * FROM issues WHERE parent_task_id = :task_id ORDER BY created_at;
```

---

## 11. Suggested React structure

```text
src/
├── api/
│   ├── client.ts
│   ├── issues.ts
│   └── metrics.ts
├── components/
│   ├── filters/
│   │   ├── WeekSelector.tsx
│   │   ├── EnvironmentFilter.tsx
│   │   ├── StatusFilter.tsx
│   │   ├── PresenceFilter.tsx
│   │   └── SearchInput.tsx
│   ├── issues/
│   │   ├── IssueCard.tsx
│   │   ├── IssueList.tsx
│   │   ├── IssueDetailDrawer.tsx
│   │   ├── ActionPresenceIndicator.tsx
│   │   └── LocationLabel.tsx
│   └── metrics/
│       ├── EnvironmentMetricCard.tsx
│       └── CompletionFraction.tsx
├── pages/
│   ├── OverviewPage.tsx
│   └── IssuesPage.tsx
├── hooks/
│   ├── useIssueFilters.ts
│   ├── useIssueDetail.ts
│   └── useWeekRange.ts
├── types/
│   └── api.ts
└── router/
    └── routes.tsx
```

Recommended routes:

```text
/                     Weekly overview
/issues               Filtered issue list
/issues/:taskId        Optional shareable detail route
```

The drawer can synchronize with `taskId` in the URL so a detail view remains linkable.

---

## 12. Frontend request lifecycle

### Overview load

```text
Read week/filter values from URL
    ↓
GET /api/meta
GET /api/metrics
    ↓
Render environment metric cards
```

### Issue-list load

```text
Read URL filters
    ↓
GET /api/issues?...filters
    ↓
Render issue cards and pagination
```

### Drawer open

```text
User clicks issue card
    ↓
Store selected task ID in route/query state
    ↓
Open drawer with loading skeleton
    ↓
GET /api/issues/{task_id}
    ↓
Render full details
```

### Refresh

```text
User clicks Refresh
    ↓
POST /api/refresh
    ↓
Poll GET /api/refresh/status
    ↓
On success, reload /api/meta, /api/metrics, and /api/issues
```

---

## 13. TypeScript response types

```ts
export type Environment = "production" | "uat" | "unknown";

export interface PresenceField {
  present: boolean;
  value?: string | null;
}

export interface IssueLocation {
  folder_id: string | null;
  folder_name: string | null;
  list_id: string | null;
  list_name: string | null;
}

export interface IssueCardData {
  task_id: string;
  custom_id: string | null;
  title: string;
  environment: Environment;
  status: string | null;
  location: IssueLocation;
  date_created_utc: string | null;
  is_subtask: boolean;
  parent_task_id: string | null;
  rca: Pick<PresenceField, "present">;
  ca: Pick<PresenceField, "present">;
  pa: Pick<PresenceField, "present">;
}

export interface IssueDetailData extends IssueCardData {
  url: string | null;
  date_updated_utc: string | null;
  date_closed_utc: string | null;
  locations: IssueLocation[];
  rca: PresenceField;
  ca: PresenceField;
  pa: PresenceField;
  parent: IssueCardData | null;
  subtasks: IssueCardData[];
}
```

---

## 14. Loading, empty, and error states

The UI must explicitly handle:

| State | Expected behavior |
|---|---|
| Initial loading | Skeleton metric cards and issue cards |
| Filter change | Keep previous list visible with subtle loading indicator |
| No matching issues | Explain which period/filter returned no issues |
| Detail loading | Drawer skeleton |
| Detail not found | Drawer error with close action |
| API unavailable | Retry action and clear message |
| Refresh running | Disable Refresh and show progress |
| Refresh failed | Preserve old data and show failure message |
| Stale data | Show last successful sync timestamp warning |
| Unknown environment | Show neutral badge and permit filtering |

---

## 15. Date handling

- API timestamps are ISO 8601 UTC values.
- Display dates in `Asia/Kolkata`.
- Never compare formatted date strings in the frontend.
- Use exclusive end boundaries.
- The backend owns filtering accuracy.
- The frontend owns human-readable labels.

Recommended labels:

```text
This week: Jul 13 – Jul 19, 2026
Last week: Jul 6 – Jul 12, 2026
```

---

## 16. Security and operational rules

- ClickUp token stays in `secrets_local.py` on the backend machine.
- PostgreSQL password stays in `secrets_local.py`.
- No credentials are placed in Vite environment variables.
- The frontend receives only API data.
- Refresh executes one fixed server-side command.
- SQL parameters must be bound parameters, never string concatenation.
- API page size should have a maximum, such as 100.
- ClickUp URLs should open with `rel="noopener noreferrer"`.

---

## 17. Minimum implementation for today

The first functional localhost version is complete when it supports:

1. Current-week and last-week selection.
2. Production and UAT overview cards.
3. RCA/CA/PA fractions.
4. Environment, status, RCA, CA, PA, search, and subtask filters.
5. Paginated issue cards.
6. A right-side detail drawer.
7. Full RCA/CA/PA text in the drawer.
8. Open-in-ClickUp link.
9. Loading, no-results, and API-error states.
10. Last successful synchronization timestamp.
11. Filter state preserved in the URL.
12. Data loaded only from FastAPI.

---

## 18. Acceptance tests

- Production metric count equals the number of Production issue records for the same period and subtask policy.
- `RCA 8/12` means eight of the twelve filtered issues have `rca_present = true`.
- The selected week uses Monday start and exclusive next-Monday end.
- Clicking a Production/UAT card opens the correct filtered list.
- Clicking an issue opens its drawer without losing list filters.
- Missing PA displays `Not provided in ClickUp.` rather than a blank section.
- Closing the drawer returns focus to the previously clicked card.
- Subtasks do not affect default KPI totals.
- Enabling subtasks changes both list and metric requests consistently.
- Changing a filter never contacts ClickUp.
- A failed refresh keeps the previous data visible.
- Refresh cannot run twice concurrently.

---

## 19. Next backend implementation order

1. Create the PostgreSQL database and run `crd_postgresql_schema.sql`.
2. Add local PostgreSQL values to `secrets_local.py`.
3. Enable `CRD_WRITE_TO_POSTGRES = True`.
4. Run `CRD.py` and verify current records, locations, sync runs, and snapshots.
5. Implement `/api/health` and `/api/meta`.
6. Implement weekly `/api/metrics`.
7. Implement filtered `/api/issues` with pagination.
8. Implement `/api/issues/{task_id}` with parent/subtask information.
9. Implement refresh locking and status endpoints.
10. Connect the React frontend to the localhost API.
