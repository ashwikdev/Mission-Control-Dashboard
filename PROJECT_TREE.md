# Mission Control project tree

Use this map to load only the files relevant to a change.

## Runtime flow

```text
ClickUp -> etl/CRD.py -> PostgreSQL -> backend/routes/* -> frontend/src/api/crd.ts -> React UI
```

## Entry points

- Backend: `backend/main.py` (`backend.main:app`)
- ETL: `etl/CRD.py`
- Frontend: `frontend/src/main.tsx`
- Local launcher: `start-dev.sh`
- Database migration: `sql/migrations/004_multi_project.sql`

## Backend

```text
backend/
|-- main.py                 # FastAPI assembly, middleware, global error handlers
|-- api_models.py           # API request models; future canonical responses
|-- config.py               # runtime settings and ETL path
|-- database.py             # PostgreSQL connections and transactions
|-- errors.py               # stable API error contract
|-- query_helpers.py        # safe filters, date conditions, sort allow-list
|-- response_mappers.py     # database rows -> API payload fragments
|-- route_support.py        # project resolution and database-error mapping
|-- clickup_service.py      # ClickUp client, discovery, field mapping
|-- sync_service.py         # ETL subprocess and refresh state
`-- routes/
    |-- shared.py           # health and metadata
    |-- projects.py         # project list/create/detail/delete
    |-- metrics.py          # portfolio and project metrics
    |-- issues.py           # issue list/filter/detail
    `-- refresh.py          # refresh start/status and legacy aliases
```

## AI analysis

```text
agent/                              # database-independent scoring and Codex validation
backend/routes/ai.py                # latest result, queue request, run status
backend/repositories/               # source context and separate AI persistence
backend/workers/                    # outbox dispatcher and AI worker
sql/migrations/005_source_ai_outbox.sql
sql/ai/001_ai_schema.sql
frontend/src/components/ai/        # score badge and drawer assessments
```

Operations guide: `docs/AI_ANALYSIS_PIPELINE.md`.

## ETL and database

```text
etl/
|-- CRD.py                         # stable executable/compatibility wrapper
|-- config.py                      # CLI, logging, and ETL settings
|-- normalization.py               # pure value helpers and record hashing
|-- extraction.py                  # ClickUp paging, merging, record assembly
|-- discovery_store.py             # List and field-mapping persistence
|-- issue_store.py                 # issue, location, snapshot persistence
|-- sync_store.py                  # lock, project, and sync lifecycle state
`-- runner.py                      # transaction-aware orchestration
sql/migrations/004_multi_project.sql # V4 schema migration
sql/verify_v4.sql                  # migration checks
sql/rollback_notes.md              # rollback procedure
backend/current_schema.sql         # temporary pre-V4 schema reference
```

ETL module guide: `docs/refactoring/ETL_CRD_USER_MANUAL.md`.

## Frontend

```text
frontend/src/
|-- main.tsx                 # providers, router, global CSS import
|-- App.tsx                  # route definitions
|-- api/client.ts            # HTTP transport and API errors
|-- api/crd.ts               # Mission Control API functions
|-- types/api.ts             # frontend API contracts
|-- context/ProjectsContext.tsx
|-- pages/OverviewPage.tsx   # portfolio and project metrics
|-- pages/IssuesPage.tsx     # issue search/filter/list/detail flow
|-- components/AppShell.tsx  # global layout and selected project
|-- components/ProjectSidebar.tsx
|-- components/IssueFiltersPanel.tsx
|-- components/IssueCard.tsx
|-- components/IssueDetailDrawer.tsx
|-- components/EnvironmentMetricCard.tsx
|-- components/RefreshButton.tsx
|-- components/WeekSelector.tsx
|-- hooks/                   # URL filters, dates, debouncing
|-- utils/                   # date and display formatting
|-- styles.css               # ordered stylesheet import manifest
`-- styles/                  # tokens, capabilities, V4 overrides, responsive rules
```

CSS module guide: `docs/refactoring/FRONTEND_STYLES_USER_MANUAL.md`.

## Smallest context by task

| Change | Load these files first |
| --- | --- |
| Project onboarding | `routes/projects.py`, `clickup_service.py`, `api_models.py`, project frontend files |
| Metrics | `routes/metrics.py`, `query_helpers.py`, `OverviewPage.tsx`, `types/api.ts` |
| Issue filters/list | `routes/issues.py`, `query_helpers.py`, `IssuesPage.tsx`, `IssueFiltersPanel.tsx` |
| Issue detail | `routes/issues.py`, `IssueDetailDrawer.tsx`, `types/api.ts` |
| AI score/list | `ai_analysis_repository.py`, `routes/issues.py`, `AIScoreBadge.tsx` |
| AI detail | `routes/ai.py`, `api/ai.ts`, `AIAnalysisPanel.tsx`, `types/ai.ts` |
| Refresh | `routes/refresh.py`, `sync_service.py`, `RefreshButton.tsx` |
| ClickUp fields | `clickup_service.py`, `etl/extraction.py`, `etl/normalization.py` |
| ETL orchestration | `etl/runner.py`, `etl/sync_store.py`, `etl/config.py` |
| ETL persistence | relevant `etl/*_store.py`, `runner.py`, database migration/schema |
| Global UI | `styles/00-tokens-base.css`, capability stylesheet, owning React component |
| API contract | route file, `api_models.py`, `types/api.ts`, relevant tests |

## Tests and verification

```text
tests/test_contract_helpers.py
tests/test_etl_helpers.py
tests/test_terag.py
frontend/src/api/crd.test.ts
frontend/src/components/ActionPresenceIndicator.test.tsx
frontend/src/utils/date.test.ts
```

Run:

```bash
.venv/bin/python -m pytest -q
cd frontend && npm test && npm run build
```

## AI project knowledge

- `AGENTS.md` — mandatory repository workflow for compatible AI agents
- `terag` — build/query entry point for task-specific context packs
- `project-intelligence/TERAG_WORKFLOW.md` — usage and tool integration
- `project-intelligence/terag-config.json` — indexed files and search aliases
- `project-intelligence/scripts/terag.py` — local hybrid retrieval engine
- `project-intelligence/architecture.yaml` — layer boundaries
- `project-intelligence/modules.yaml` — capability ownership
- `project-intelligence/api-contracts.yaml` — route inventory
- `project-intelligence/database-map.yaml` — tables and relationships
- `project-intelligence/COMMUTE_GUIDE.md` — development roadmap
- `docs/refactoring/` — safe split plans and invariants

Generated graph files are optional and regeneratable. Do not load
`node_modules`, `.venv`, snapshots, reports, logs, dumps, or generated graphs
unless the task explicitly requires them.

Before an AI-assisted change, run:

```bash
./terag query "<task>" --budget 2500
```
