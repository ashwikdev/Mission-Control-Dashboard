# Mission Control

Mission Control is a React dashboard backed by FastAPI and PostgreSQL. ClickUp
data is synchronized by `etl/CRD.py`.

## Requirements

- Python 3.12+
- Node.js 22+
- PostgreSQL containing the Mission Control schema
- A local `secrets_local.py` with ClickUp and PostgreSQL credentials

The copied project already contains the existing local `secrets_local.py`. It is
ignored by Git and must never be committed or shared.

## First-time setup

From this directory:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cd frontend
npm ci
cd ..
```

For an existing V3 database, apply and verify the V4 migration once:

```bash
psql -h localhost -U crd_app -d crd_dashboard \
  -v ON_ERROR_STOP=1 -f sql/migrations/004_multi_project.sql
psql -h localhost -U crd_app -d crd_dashboard -f sql/verify_v4.sql
```

Review `sql/rollback_notes.md` before migration. Do not reapply a production
migration without first confirming the database's current schema.

For AI analysis, apply the source outbox migration and initialize the separate
AI database using `sql/ai/001_ai_schema.sql`. See `docs/AI_ANALYSIS_PIPELINE.md`.

## Run locally

Start both services:

```bash
./start-dev.sh
```

Then open `http://127.0.0.1:5173`. The frontend calls the API at
`http://127.0.0.1:8000/api` by default.

To run the services separately:

```bash
.venv/bin/python -m uvicorn backend.main:app --reload
cd frontend && npm run dev
```

## Validation

```bash
.venv/bin/python -m pytest -q
cd frontend
npm test
npm run build
```

## Important source areas

- `backend/` - API, database access, ClickUp discovery, refresh orchestration
- `etl/` - ClickUp extraction and PostgreSQL synchronization
- `frontend/src/` - React application
- `sql/` - V4 migration, verification, and rollback notes
- `tests/` - backend contract checks
- `project-intelligence/` - next-stage architecture metadata and scanners

See `MIGRATION_FILE_MANIFEST.md` for the audit and decluttering rationale.

## AI development context

Build or refresh the local tree-enhanced retrieval index:

```bash
./terag build
```

Before a change, retrieve a compact context pack instead of loading the whole
repository:

```bash
./terag query "add severity filtering to issues" --budget 2500
```

See `AGENTS.md` and `project-intelligence/TERAG_WORKFLOW.md` for the workflow.
