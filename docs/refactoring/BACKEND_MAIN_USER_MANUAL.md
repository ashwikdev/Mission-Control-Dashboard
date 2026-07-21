# `backend/main.py` user manual and safe split plan

## Purpose

`backend/main.py` is the HTTP boundary of Mission Control. It creates the
FastAPI application, validates requests, queries PostgreSQL, calls ClickUp
discovery and refresh services, formats responses, and registers exception
handlers.

Run it from the repository root:

```bash
.venv/bin/python -m uvicorn backend.main:app --reload
```

The public compatibility contract is `backend.main:app`. Keep that import valid
throughout refactoring because `start-dev.sh`, deployment commands, and tooling
depend on it.

## Implementation status

- Phase 0 started: helper characterization coverage increased from 3 to 16 tests.
- Phase 1 complete: `api_models.py`, `query_helpers.py`, and
  `response_mappers.py` now own the extracted pure concerns.
- `backend.main` still re-exports the moved names for compatibility.
- Phase 2 complete: all routes now live under `backend/routes/` by capability.
- `backend/main.py` is now a 106-line application assembly and error boundary.
- SQL remains inside capability routers; repository extraction is the next phase.

## Current request flow

```text
React client
  -> FastAPI route in backend/main.py
  -> validation/filter helpers
  -> PostgreSQL or ClickUp/refresh service
  -> dictionary response
  -> frontend/src/api/crd.ts
```

## Existing supporting modules

| Module | Current job |
| --- | --- |
| `backend/config.py` | Runtime settings, CORS, limits, timezone, ETL path |
| `backend/database.py` | PostgreSQL connection and transaction contexts |
| `backend/errors.py` | `ApiError`, error payloads, API error handler |
| `backend/clickup_service.py` | ClickUp requests, scope/list discovery, field audit |
| `backend/sync_service.py` | Starts ETL subprocesses and stores in-memory refresh state |
| `backend/main.py` | Everything at the HTTP/API layer plus embedded SQL |

## What `main.py` currently owns

Line numbers describe the pre-split file and are navigation hints, not stable
interfaces.

| Area | Current symbols/routes | Data or service dependency |
| --- | --- | --- |
| App assembly | `app`, CORS, logging | FastAPI, `config.py`, `errors.py` |
| Request types | `CreateProjectRequest`, filter literals | Pydantic |
| Shared formatting | `iso_or_none`, `json_list`, `format_period_label` | Python values |
| Date/query logic | `require_valid_date_range`, `append_date_conditions` | Reporting timezone |
| Metrics mapping | `empty_metrics`, `percentage`, `metrics_from_row` | Aggregate SQL rows |
| Project mapping | `project_summary`, `resolve_project_id` | `projects` table |
| Health/meta | `GET /api/health`, `GET /api/meta` | All reporting tables, refresh state |
| Projects | list/create/detail/delete routes | ClickUp discovery; project tables |
| Metrics | portfolio and project metrics routes | `projects`, `issues` |
| Issue filtering | `build_issue_conditions`, `location_object` | Query parameters and SQL fragments |
| Issues | list and detail routes | `issues`, `issue_locations`, parent/subtasks |
| Refresh | project and legacy refresh routes | `sync_service.py` |
| Error boundary | validation, PostgreSQL, unhandled handlers | `errors.py`, logging |

## Route ownership

| Capability | Routes |
| --- | --- |
| Shared | `GET /api/health`, `GET /api/meta` |
| Projects | `GET/POST /api/projects`, `GET/DELETE /api/projects/{project_id}` |
| Metrics | `GET /api/projects/metrics`, `GET /api/metrics` |
| Issues | `GET /api/issues`, `GET /api/issues/{task_id}` |
| Sync | project refresh routes and legacy `/api/refresh` routes |

The legacy refresh routes automatically resolve the only active project. They
must continue returning a 422 error when multiple projects are active.

## Behavioral invariants

Do not change these during the structural split:

1. All existing paths, methods, query parameter names, status codes, and error
   codes remain identical.
2. Date ranges use an exclusive `to` boundary and the configured reporting
   timezone.
3. Metrics exclude subtasks unless `include_subtasks=true`.
4. Issue queries always require `is_reportable = TRUE`.
5. Project creation performs ClickUp discovery before persistence, rejects
   duplicates, records list/field mappings transactionally, then starts sync.
6. A created project remains recorded with warning state if its initial refresh
   cannot start.
7. A running project refresh blocks deletion.
8. Issue detail always returns arrays for locations, parents, and subtasks.
9. SQL values remain parameterized. Only allow-listed sort expressions may be
   interpolated.
10. PostgreSQL failures retain the existing safe API error shape.

## Target module layout

```text
backend/
|-- main.py                    # app assembly and stable `app` export only
|-- api_models.py              # Pydantic requests and canonical responses
|-- query_helpers.py           # date filters, issue filters, safe sort mapping
|-- response_mappers.py        # database row -> API object conversion
|-- route_support.py           # project resolution and database error mapping
|-- routes/
|   |-- __init__.py            # combines routers
|   |-- shared.py              # health and metadata
|   |-- projects.py            # project CRUD endpoints
|   |-- metrics.py             # portfolio and project metrics endpoints
|   |-- issues.py              # issue list and detail endpoints
|   `-- refresh.py             # project and legacy refresh endpoints
|-- repositories/
|   |-- projects.py            # project/list/mapping SQL
|   |-- metrics.py             # metric aggregation SQL
|   `-- issues.py              # issue list/detail SQL
|-- config.py
|-- database.py
|-- errors.py
|-- clickup_service.py
`-- sync_service.py
```

This is intentionally capability-sized. Avoid one file per function; that
would increase navigation and token overhead.

## Module responsibilities after the split

### `main.py`

- Create `FastAPI`.
- Add CORS and exception handlers.
- Include the combined API router.
- Export `app`.
- Contain no business SQL.

### `api_models.py`

- Own `CreateProjectRequest` and response models.
- Define nested project, metrics, issue, pagination, and refresh shapes.
- Make missing arrays/defaults explicit instead of relying on frontend repair.
- Stay independent of database and ClickUp clients.

### `query_helpers.py`

- Own filter literals and `SORT_SQL`.
- Validate date ranges.
- Build parameterized date and issue conditions.
- Contain no connection management and execute no SQL.

### `response_mappers.py`

- Own `iso_or_none`, `json_list`, metrics mapping, project summaries, and
  location mapping.
- Be pure and easy to unit test.

### `routes/*`

- Translate HTTP input into service/repository calls.
- Select response status and response model.
- Avoid large SQL strings and reusable transformation logic.
- Keep routers grouped by capability so an AI agent loads only one area.

### `repositories/*`

- Own SQL and PostgreSQL row retrieval.
- Accept explicit connection or transaction objects for multi-write operations.
- Return rows/domain-shaped dictionaries, never FastAPI responses.
- Do not call ClickUp or start refreshes.

## Safe execution sequence

### Phase 0: lock behavior before moving code

Add characterization tests for:

- Every route's method, path, status, and top-level response keys.
- Project resolution with zero, one, and multiple active projects.
- Empty and populated metric mapping.
- Every issue filter and parameter order.
- Issue detail parent/subtask arrays.
- Project-create duplicate and initial-sync failure behavior.
- Refresh and delete conflict behavior.
- Validation, database, and unhandled error payloads.

Do not start extraction until these tests pass against the current file.

### Phase 1: extract pure code

1. Move request/response types to `api_models.py`.
2. Move filter construction to `query_helpers.py`.
3. Move row formatting to `response_mappers.py`.
4. Re-export temporarily from `main.py` if tests import old symbol locations.
5. Run all tests and compare `/openapi.json` before and after.

This phase changes imports only; route bodies and SQL remain in place.

### Phase 2: extract routers without changing route bodies

Move one capability at a time in this order:

1. `refresh.py` — smallest and already delegates to `sync_service.py`.
2. `shared.py` — health and metadata.
3. `metrics.py` — read-only SQL.
4. `issues.py` — complex read-only SQL and payload mapping.
5. `projects.py` — transactional writes and ClickUp discovery, highest risk.

Use `APIRouter(prefix="/api")`. Register static project routes such as
`/projects/metrics` before `/projects/{project_id}` and keep issue list/detail
ordering unchanged. After each move, verify route inventory and tests.

### Phase 3: extract repositories

For each router, move SQL into the matching repository without changing the SQL
text or transaction boundary. Start with read-only metrics, then issues, then
projects. Commit each capability independently.

Project onboarding must remain one transaction across the project,
`project_lists`, and `project_field_mappings` writes.

### Phase 4: enforce response contracts

Add `response_model=` only after route extraction is stable. Compare actual
payloads with `frontend/src/types/api.ts`; fix contract differences explicitly
instead of silently normalizing them in the browser.

## Verification gate after every phase

```bash
.venv/bin/python -m compileall -q backend tests
.venv/bin/python -m pytest -q
.venv/bin/python -c 'from backend.main import app; print(len(app.routes))'
cd frontend && npm test && npm run build
```

Also save and compare `/openapi.json`, call `/api/health`, and exercise one
project, metrics, issue-list, issue-detail, and refresh request against the
development database.

## AI navigation rule

For a route change, load only `main.py`, its capability router, the matching
repository, the relevant response models, and the frontend API type. Do not load
all backend routes. This is the intended token-efficient working set.
