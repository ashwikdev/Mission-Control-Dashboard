# Codex Agent Implementation Guide for Mission Control CRD

## 1. Purpose

This document is the implementation directive for integrating the uploaded Codex-based customer-defect analysis prototype into the existing Mission Control CRD application.

The target production behavior is:

```text
ClickUp
  -> etl/CRD.py
  -> CRD source PostgreSQL database
  -> analysis outbox
  -> AI dispatcher and worker
  -> Codex agent generation scripts
  -> separate AI PostgreSQL database
  -> FastAPI
  -> React frontend
```

The following boundary is mandatory:

```text
ClickUp access                 -> ETL only
Source issue normalization     -> ETL and shared domain code
Source issue persistence       -> CRD source database
AI generation and scoring      -> agent scripts only
Job orchestration              -> backend workers
AI result persistence          -> separate AI database
Frontend data delivery         -> FastAPI only
```

The production agent must not retrieve tasks directly from ClickUp. It must receive a prepared issue context read from the existing CRD database.

---

## 2. Mandatory repository discovery before implementation

Codex must not begin by searching the entire repository blindly or editing the first matching file.

It must use the repository intelligence assets in this order.

### 2.1 Confirm the repository root

Start at the Mission Control repository root. Confirm the expected entry points:

```text
backend/main.py
etl/CRD.py
frontend/src/main.tsx
sql/migrations/004_multi_project.sql
PROJECT_TREE.md
project-intelligence/
```

The current runtime is:

```text
ClickUp -> etl/CRD.py -> PostgreSQL -> backend/routes/* -> frontend/src/api/crd.ts -> React UI
```

### 2.2 Inspect the uploaded prototype directory in the root

The uploaded ZIP extracts into this exact directory:

```text
<repository-root>/customer-defect-agent (Copy)/
```

Codex must explicitly check for this directory before designing or implementing the AI capability.

Required check:

```bash
test -d "customer-defect-agent (Copy)"
```

If the directory is not present, stop implementation and report that the prototype directory must be extracted into the repository root.

Do not silently substitute a different package or recreate its behavior from memory.

### 2.3 Inspect only the relevant prototype files first

Load these files from the prototype:

```text
customer-defect-agent (Copy)/app/ai_review_models.py
customer-defect-agent (Copy)/app/models.py
customer-defect-agent (Copy)/app/services/codex_review_service.py
customer-defect-agent (Copy)/app/services/quality_scoring_service.py
customer-defect-agent (Copy)/app/services/task_review_service.py
customer-defect-agent (Copy)/app/clickup/parser.py
customer-defect-agent (Copy)/tests/test_quality_scoring_service.py
customer-defect-agent (Copy)/app/bitbucket/client.py
customer-defect-agent (Copy)/app/bitbucket/search_service.py
customer-defect-agent (Copy)/docs/bitbucket_integration_notes.md
```

The prototype has already demonstrated these reusable capabilities:

- Pydantic-validated structured Codex output.
- Documentation-quality scoring for RCA, CA and PA.
- Prompt rules that prevent fabricated technical claims.
- Normalization of RCA, CA and PA fields.
- A task-review model that combines source fields and deterministic scores.
- Read-only Bitbucket branch, commit and pull-request discovery.

### 2.4 Do not load or migrate prototype-only artifacts

Do not load, commit, copy or depend on:

```text
customer-defect-agent (Copy)/.env
customer-defect-agent (Copy)/.venv/
customer-defect-agent (Copy)/__pycache__/
customer-defect-agent (Copy)/.pytest_cache/
customer-defect-agent (Copy)/streamlit_app.py
```

Reasons:

- `.env` may contain active secrets.
- `.venv` is environment-specific and oversized.
- Streamlit is a prototype UI and is not part of the React/FastAPI production architecture.
- The production agent must not contain its own ClickUp retrieval workflow.

### 2.5 Load project YAML authority files

Before selecting implementation files, inspect:

```text
project-intelligence/architecture.yaml
project-intelligence/modules.yaml
project-intelligence/api-contracts.yaml
project-intelligence/database-map.yaml
project-intelligence/COMMUTE_GUIDE.md
```

If present, also inspect:

```text
project-intelligence/repository-map.yaml
project-intelligence/agent-capabilities.yaml
project-intelligence/tool-permissions.yaml
```

These YAML files are authoritative for:

- Layer boundaries.
- Capability ownership.
- Allowed dependencies.
- Existing route contracts.
- Database tables and relationships.
- Agent tool permissions.

Do not implement a file layout or route that contradicts these files without updating the relevant YAML and documenting the architectural decision.

### 2.6 Use generated graphs for impact analysis

Check for:

```text
project-intelligence/generated/code-graph.json
project-intelligence/generated/code-graph.mmd
project-intelligence/generated/symbols.json
project-intelligence/generated/routes.json
project-intelligence/generated/component-tree.json
project-intelligence/generated/impact-index.json
```

Use the graph to identify:

```text
IMPORTS
CALLS
RENDERS
REQUESTS_API
HANDLED_BY
QUERIES
WRITES_TO
READS_FROM
VALIDATES_WITH
TESTED_BY
DEPENDS_ON
```

The graph is the dependency and change-impact authority. YAML is the architecture and ownership authority.

Do not edit generated graph files manually. Regenerate them after implementation.

### 2.7 Use TERAG support without assuming its internal design

The repository is expected to contain TERAG support. TERAG is repository-defined and must be discovered from the codebase rather than reimplemented from assumptions.

Search for its exact implementation and manifests:

```bash
find . -path './node_modules' -prune \
       -o -path './.venv' -prune \
       -o -iname '*terag*' -print

grep -RniE 'TERAG|T-ERAG|terag' \
  --exclude-dir=node_modules \
  --exclude-dir=.venv \
  --exclude-dir=.git .
```

Codex must determine from repository evidence:

- The TERAG entry point.
- Its input contract.
- Its retrieval output contract.
- Whether it consumes graph, YAML, embeddings, symbols or documents.
- Its filtering and token-budget behavior.
- How its results are cited or traced.

TERAG must be used as a context-retrieval provider only. It must not bypass module ownership, architecture rules, API contracts or tool permissions.

Recommended context selection order:

```text
PROJECT_TREE.md
  -> architecture.yaml
  -> modules.yaml
  -> generated dependency graph
  -> TERAG semantic retrieval
  -> selected source symbols and tests
```

If TERAG is absent or incomplete, continue with deterministic graph and YAML retrieval and record the limitation. Do not invent a new TERAG implementation as part of this capability unless explicitly requested.

---

## 3. Required architectural outcome

### 3.1 Source database

The existing CRD database remains the system of record for data extracted from ClickUp.

Suggested logical name:

```text
crd_dashboard
```

It stores:

- Projects.
- Issues.
- Locations.
- RCA, CA and PA source text.
- Source task metadata.
- Sync history.
- AI-relevant source hash.
- Analysis outbox events.

### 3.2 AI database

Create a separate PostgreSQL database for AI-generated data.

Suggested logical name:

```text
crd_ai
```

It stores:

- Analysis jobs.
- Immutable analysis runs.
- Agent context snapshots.
- RCA assessments.
- CA assessments.
- PA assessments.
- Overall insights.
- Model and prompt versions.
- Human review decisions.
- Future code-analysis artifacts.

Do not duplicate the complete source issue table in `crd_ai`. Use logical identifiers:

```text
project_id
task_id
source_hash
```

### 3.3 Runtime components

```text
etl/CRD.py
  -> extracts and persists source data
  -> computes source hash
  -> creates outbox event

backend/workers/outbox_dispatcher.py
  -> transfers pending events into AI jobs

backend/workers/ai_analysis_worker.py
  -> reads source issue context
  -> calls agent package
  -> saves structured results

agent/
  -> deterministic scoring
  -> prompt construction
  -> Codex invocation
  -> Pydantic validation
  -> no database or ClickUp access

backend/routes/ai.py
  -> result retrieval
  -> manual reanalysis requests
  -> review actions

frontend/src/api/ai.ts
  -> AI API client

frontend/src/components/ai/*
  -> score, progress, findings and suggestions
```

---

## 4. Changes required in the ETL

### 4.1 ETL responsibility

`etl/CRD.py` remains the only ClickUp data-source reader.

It must not:

- Invoke Codex.
- Build prompts.
- Generate AI text.
- Write AI result tables.
- Wait for analysis completion.

### 4.2 Fields to persist for agent analysis

Ensure the canonical issue record contains:

```text
project_id
task_id
custom_id
title
description
markdown_description
clickup_url
environment
issue_type
status
priority
assignees
tags
created_at
updated_at
closed_at
space_id
space_name
folder_id
folder_name
list_id
list_name
parent_task_id
is_subtask
rca_text
ca_text
pa_text
rca_present
ca_present
pa_present
source_updated_at
raw_task_json
ai_source_hash
```

Optional later fields:

```text
comment_count
selected comments
attachment metadata
severity
reported_by
browser
device
due_date
```

### 4.3 Source hash

Compute a deterministic hash only from fields relevant to AI analysis.

Recommended source material:

```json
{
  "title": "...",
  "description": "...",
  "environment": "production",
  "status": "done",
  "priority": "normal",
  "rca": "...",
  "ca": "...",
  "pa": "..."
}
```

Use stable key ordering and UTF-8 encoding.

The hash must not include volatile values such as:

- Sync timestamp.
- Last-seen timestamp.
- Database row ID.
- Generated AI status.

### 4.4 Analysis outbox

Create an outbox event only when:

- A CRD is first inserted.
- The AI source hash changes.
- An administrator explicitly requests a forced run.

Do not create a new event for an unchanged issue on every ETL refresh.

Recommended source-database table:

```sql
CREATE TABLE analysis_outbox (
    id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL,
    task_id TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'issue_ready_for_analysis',
    status TEXT NOT NULL DEFAULT 'pending',
    attempt_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    claimed_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    UNIQUE (project_id, task_id, source_hash, event_type)
);
```

Write the issue update and outbox event in the same source-database transaction.

---

## 5. Agent package implementation

### 5.1 Production agent contract

The agent package must expose a database-independent function:

```python
def analyze_issue(
    context: IssueAnalysisContext,
) -> IssueAnalysisResult:
    ...
```

The input must be a normalized Pydantic model, not a database row and not raw ClickUp data.

The output must be a validated Pydantic model.

### 5.2 Agent input example

```json
{
  "project_id": 12,
  "task_id": "86d3df1ph",
  "custom_id": "NG-9191",
  "title": "Comments not displaying properly",
  "description": "Approval comments render incorrectly.",
  "environment": "production",
  "status": "done",
  "priority": "normal",
  "rca": "Existing RCA text",
  "ca": "Existing CA text",
  "pa": "Existing PA text",
  "location": {
    "folder": "NVT Teacher",
    "list": "List"
  },
  "supporting_fields": {}
}
```

### 5.3 Agent output example

```json
{
  "task_summary": "...",
  "overall_score": 76,
  "overall_confidence": 0.87,
  "fields": {
    "rca": {
      "applicable": true,
      "score": 82,
      "confidence": 0.90,
      "rating": "good",
      "summary": "...",
      "strengths": [],
      "weaknesses": [],
      "missing_information": [],
      "suggested_text": "..."
    },
    "ca": {},
    "pa": {}
  },
  "cross_field_findings": [],
  "recommended_tests": [],
  "important_limitation": "Assessment is based on stored task data."
}
```

### 5.4 Reuse mapping from the prototype

| Prototype file | Production destination | Action |
|---|---|---|
| `app/ai_review_models.py` | `agent/contracts.py` | Reuse and extend Pydantic schemas |
| `app/models.py` | `agent/contracts.py` or `agent/domain.py` | Reuse task review concepts |
| `app/services/quality_scoring_service.py` | `agent/scoring/quality_scoring.py` | Reuse deterministic scoring |
| `app/services/task_review_service.py` | `agent/task_review_builder.py` | Adapt to normalized DB context |
| `app/services/codex_review_service.py` | `agent/providers/codex_cli_provider.py` | Reuse structured Codex invocation |
| `app/clickup/parser.py` | ETL/shared normalization module | Reuse field normalization only |
| `app/bitbucket/*` | Future `agent/repository/bitbucket_*` | Preserve read-only capability |
| `streamlit_app.py` | None | Do not migrate |

### 5.5 Remove ClickUp dependency from the agent

Production agent settings must not require:

```text
CLICKUP_API_TOKEN
CLICKUP workspace ID
ClickUp Space ID
ClickUp List ID
```

Agent settings may include:

```text
CODEX_COMMAND
CODEX_MODEL
CODEX_REVIEW_TIMEOUT
CODEX_SANDBOX
AI_PROMPT_VERSION
AI_RUBRIC_VERSION
```

The allowed Codex sandbox for Phase 1 remains:

```text
read-only
```

### 5.6 Prompt invariants

Preserve the prototype's core safety rules:

- Score documentation quality, not technical correctness.
- Do not fabricate technical causes.
- Treat missing technical evidence as unknown.
- Use investigation questions for missing information.
- Do not invent files, classes, commits, logs, tests, tables or deployments.
- Suggested text must preserve known facts or use explicit placeholders.
- Return JSON only and validate it with Pydantic.

### 5.7 Graph, YAML and TERAG context in later phases

Phase 1 agent context comes only from the source issue database.

A later `repository_analysis` mode may add code context, but must retrieve it through:

```text
architecture YAML
  -> module ownership YAML
  -> dependency graph
  -> TERAG retrieval
  -> allowlisted source symbols
```

The model must receive an evidence manifest containing:

```text
repository commit
files loaded
symbols loaded
retrieval reasons
graph paths used
TERAG result identifiers
token count
```

Do not claim repository validation when only ClickUp-derived database fields were analyzed.

---

## 6. Separate AI database schema

Create a dedicated migration or bootstrap script for `crd_ai`.

### 6.1 `analysis_jobs`

```sql
CREATE TABLE analysis_jobs (
    id UUID PRIMARY KEY,
    project_id BIGINT NOT NULL,
    task_id TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    trigger_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    attempt_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    claimed_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_code TEXT,
    error_message TEXT,
    UNIQUE (project_id, task_id, source_hash, trigger_type)
);
```

### 6.2 `analysis_runs`

```sql
CREATE TABLE analysis_runs (
    id UUID PRIMARY KEY,
    job_id UUID NOT NULL REFERENCES analysis_jobs(id),
    project_id BIGINT NOT NULL,
    task_id TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    model_provider TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT,
    prompt_version TEXT NOT NULL,
    rubric_version TEXT NOT NULL,
    context_json JSONB NOT NULL,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    failed_at TIMESTAMPTZ,
    input_token_count INTEGER,
    output_token_count INTEGER,
    error_code TEXT,
    error_message TEXT
);
```

### 6.3 `field_assessments`

```sql
CREATE TABLE field_assessments (
    id BIGSERIAL PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES analysis_runs(id),
    field_type TEXT NOT NULL,
    source_text TEXT,
    applicable BOOLEAN NOT NULL DEFAULT TRUE,
    deterministic_score INTEGER,
    ai_score INTEGER,
    confidence NUMERIC(5,4),
    rating TEXT,
    summary TEXT,
    strengths JSONB NOT NULL DEFAULT '[]',
    weaknesses JSONB NOT NULL DEFAULT '[]',
    missing_information JSONB NOT NULL DEFAULT '[]',
    suggested_text TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (run_id, field_type)
);
```

### 6.4 `analysis_insights`

```sql
CREATE TABLE analysis_insights (
    run_id UUID PRIMARY KEY REFERENCES analysis_runs(id),
    overall_score INTEGER,
    overall_confidence NUMERIC(5,4),
    task_summary TEXT,
    issue_category TEXT,
    suspected_layer TEXT,
    affected_components JSONB NOT NULL DEFAULT '[]',
    recommended_actions JSONB NOT NULL DEFAULT '[]',
    recommended_tests JSONB NOT NULL DEFAULT '[]',
    missing_context JSONB NOT NULL DEFAULT '[]',
    cross_field_findings JSONB NOT NULL DEFAULT '[]',
    important_limitation TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### 6.5 `analysis_reviews`

```sql
CREATE TABLE analysis_reviews (
    id BIGSERIAL PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES analysis_runs(id),
    decision TEXT NOT NULL,
    reviewer_id TEXT,
    review_notes TEXT,
    approved_rca TEXT,
    approved_ca TEXT,
    approved_pa TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### 6.6 Latest-result view

Create a view that returns the latest successful run for each logical issue:

```text
project_id
task_id
source_hash
run_id
overall_score
rca_score
ca_score
pa_score
confidence
completed_at
```

---

## 7. Dispatcher and worker implementation

### 7.1 Outbox dispatcher

Create:

```text
backend/workers/outbox_dispatcher.py
```

Responsibilities:

1. Claim pending source-database outbox rows.
2. Insert corresponding `analysis_jobs` in `crd_ai`.
3. Handle duplicate insertion idempotently.
4. Mark the source event completed only after successful job creation.
5. Record retryable failures.

The dispatcher must not call Codex.

### 7.2 AI analysis worker

Create:

```text
backend/workers/ai_analysis_worker.py
```

Responsibilities:

1. Claim a queued AI job using row locking.
2. Read the normalized issue context from the source database.
3. Verify that its current source hash equals the job source hash.
4. Create an immutable analysis run.
5. Call `agent.analyze_issue(context)`.
6. Validate output.
7. Save field assessments and overall insights transactionally.
8. Mark the run and job complete.
9. Save failure code and message on error.

The worker must have:

```text
read-only credentials for crd_dashboard
read/write credentials for crd_ai
Codex access
no ClickUp credentials
```

### 7.3 Run states

Use:

```text
queued
collecting_context
scoring
generating
validating
completed
failed
cancelled
```

Human review status is separate:

```text
unreviewed
accepted
accepted_with_edits
partially_accepted
rejected
```

---

## 8. FastAPI implementation

### 8.1 Required route module

Create:

```text
backend/routes/ai.py
```

Register it in:

```text
backend/main.py
```

### 8.2 Required endpoints

#### Latest AI result

```http
GET /api/projects/{project_id}/issues/{task_id}/ai
```

Reads from `crd_ai` and compares its source hash with the current issue hash from `crd_dashboard`.

#### Manual analysis request

```http
POST /api/projects/{project_id}/issues/{task_id}/ai-runs
```

This creates a job. It must return `202 Accepted` and must not run Codex inside the request.

#### Run status and full result

```http
GET /api/ai-runs/{run_id}
```

#### Human review

```http
POST /api/ai-runs/{run_id}/review
```

### 8.3 Stable error codes

Add:

```text
AI_RUN_NOT_FOUND
AI_JOB_ALREADY_EXISTS
AI_SOURCE_ISSUE_NOT_FOUND
AI_SOURCE_CHANGED
AI_CONTEXT_INCOMPLETE
AI_PROVIDER_UNAVAILABLE
AI_OUTPUT_INVALID
AI_DATABASE_UNAVAILABLE
AI_REVIEW_INVALID
```

Do not expose:

- SQL.
- Credentials.
- Internal filesystem paths.
- Raw subprocess command lines containing secrets.
- Full model prompts in user-facing errors.

### 8.4 Issue-list integration

Do not include full AI results in `/api/issues`.

Merge only a compact summary:

```json
{
  "status": "completed",
  "overall_score": 76,
  "stale": false,
  "completed_at": "2026-07-21T10:31:42+05:30"
}
```

Batch-query summaries for visible task IDs to avoid one AI query per issue.

---

## 9. Frontend implementation

### 9.1 New files

```text
frontend/src/api/ai.ts
frontend/src/types/ai.ts
frontend/src/components/ai/AIScoreBadge.tsx
frontend/src/components/ai/AIAnalysisPanel.tsx
frontend/src/components/ai/AIFieldAssessment.tsx
frontend/src/components/ai/AIAnalysisProgress.tsx
frontend/src/components/ai/AIReviewActions.tsx
```

### 9.2 Existing files to update

```text
frontend/src/components/IssueCard.tsx
frontend/src/components/IssueDetailDrawer.tsx
frontend/src/types/api.ts
frontend/src/api/crd.ts
```

### 9.3 UI behavior

Issue card states:

```text
Not analyzed
Queued
Analyzing
AI 76
Stale
Failed
```

Issue detail AI panel:

- Overall score.
- Confidence.
- Analysis limitation.
- RCA source text and assessment.
- CA source text and assessment.
- PA source text and assessment.
- Strengths.
- Weaknesses.
- Missing information.
- Suggested improvements.
- Cross-field findings.
- Recommended tests.
- Manual re-run.
- Human review controls.

Do not represent `N/A` as zero.

Do not use color as the only score or state indicator.

### 9.4 Polling

Poll active runs only while status is one of:

```text
queued
collecting_context
scoring
generating
validating
```

Stop polling after completion or failure.

---

## 10. Configuration

### 10.1 Backend database configuration

Add separate settings for source and AI databases.

Example logical configuration:

```text
SOURCE_DB_HOST
SOURCE_DB_PORT
SOURCE_DB_NAME
SOURCE_DB_USER
SOURCE_DB_PASSWORD

AI_DB_HOST
AI_DB_PORT
AI_DB_NAME
AI_DB_USER
AI_DB_PASSWORD
```

Follow the repository's existing local-secrets convention if environment variables are not currently used for this project.

### 10.2 Agent configuration

```text
CODEX_COMMAND=codex
CODEX_MODEL=<optional>
CODEX_REVIEW_TIMEOUT=300
CODEX_SANDBOX=read-only
AI_PROMPT_VERSION=1
AI_RUBRIC_VERSION=1
```

Never copy the prototype `.env` into production.

---

## 11. Testing requirements

### 11.1 Agent unit tests

- Missing RCA returns score zero and rating `missing`.
- Vague RCA receives a low score.
- CA and PA are assessed independently.
- PA duplicated from CA is penalized.
- Codex output validates against Pydantic schema.
- Invalid output fails without partial persistence.
- Unknown technical facts remain unknown.

### 11.2 ETL tests

- New issue creates one outbox event.
- Changed AI source fields create a new event.
- Unchanged issue creates no new event.
- Volatile sync timestamps do not change the hash.
- Source issue and outbox event are committed atomically.

### 11.3 Worker tests

- Worker claims only one job.
- Stale job hash is rejected or superseded safely.
- Successful result writes all tables transactionally.
- Provider failure marks job failed.
- Retrying does not duplicate a completed run.

### 11.4 API tests

- Manual run returns `202`.
- Latest result is project-scoped.
- Issue from another project is rejected.
- Stale result is identified correctly.
- Full result contract is stable.
- Review request validates decision and fields.

### 11.5 Frontend tests

- Score badge renders all states.
- AI panel handles loading, empty, success, stale and error states.
- `N/A` is distinct from `0`.
- Polling stops after terminal state.
- Issue drawer does not crash when AI data is absent.

### 11.6 Existing verification commands

Run the repository's existing checks and add worker/database tests:

```bash
.venv/bin/python -m pytest -q
cd frontend && npm test && npm run build
```

Then regenerate and validate the repository graph using the existing project-intelligence scripts.

---

## 12. Implementation phases

### Phase 0: Repository intelligence and prototype assessment

- Confirm `customer-defect-agent (Copy)/` exists in root.
- Inspect the listed prototype files.
- Inspect YAML authority files.
- Inspect graph and impact index.
- Locate TERAG implementation and contract.
- Produce an affected-module report before code changes.

### Phase 1: Source data and outbox

- Add required issue fields.
- Add raw task JSON.
- Add deterministic AI source hash.
- Add analysis outbox.
- Add ETL tests.

### Phase 2: AI database and fake worker result

- Create separate `crd_ai` database schema.
- Create dispatcher.
- Create worker.
- Return a fixed validated fake result.
- Verify ETL-to-frontend vertical flow.

### Phase 3: Agent migration

- Migrate Pydantic models.
- Migrate deterministic scoring.
- Adapt task-review builder to database context.
- Migrate Codex structured-output provider.
- Remove ClickUp dependency from agent package.

### Phase 4: FastAPI and frontend

- Add AI routes.
- Add compact issue summaries.
- Add AI detail panel.
- Add polling and stale state.

### Phase 5: Human review

- Add review endpoint.
- Add review persistence.
- Add accept/edit/reject UI.

### Phase 6: Repository evidence mode

- Use YAML, graph and TERAG retrieval.
- Add evidence manifests.
- Preserve read-only Bitbucket behavior.
- Clearly distinguish documentation assessment from code-validated assessment.

---

## 13. Files expected to be added

```text
agent/
├── __init__.py
├── analyze_issue.py
├── contracts.py
├── task_review_builder.py
├── prompts/
│   └── documentation_review.md
├── providers/
│   └── codex_cli_provider.py
├── scoring/
│   └── quality_scoring.py
└── validators/
    └── output_validator.py

backend/
├── ai_database.py
├── source_database.py
├── repositories/
│   ├── ai_analysis_repository.py
│   └── issue_analysis_repository.py
├── workers/
│   ├── outbox_dispatcher.py
│   └── ai_analysis_worker.py
└── routes/
    └── ai.py

sql/
├── migrations/
│   └── 005_source_ai_outbox.sql
└── ai/
    ├── 001_ai_schema.sql
    └── verify_ai_schema.sql

frontend/src/
├── api/ai.ts
├── types/ai.ts
└── components/ai/
    ├── AIScoreBadge.tsx
    ├── AIAnalysisPanel.tsx
    ├── AIFieldAssessment.tsx
    ├── AIAnalysisProgress.tsx
    └── AIReviewActions.tsx
```

Adjust exact paths only when the YAML module map and current codebase conventions require it.

---

## 14. Prohibited implementation shortcuts

Do not:

- Call ClickUp from the agent package.
- Call Codex from `CRD.py`.
- Call Codex synchronously from a FastAPI route.
- Store AI results in React state only.
- Copy the Streamlit application into the frontend.
- Copy the prototype `.env` or `.venv`.
- Reanalyse every issue on every refresh.
- Treat documentation score as technical truth.
- Load the entire repository into the model.
- Ignore graph impact or YAML ownership.
- Let TERAG override architecture or permission rules.
- Modify generated graph files manually.
- Add direct writes to ClickUp or Bitbucket in Phase 1.
- Push directly to protected branches.

---

## 15. Definition of done

Implementation is complete only when:

1. `CRD.py` remains the only ClickUp reader.
2. New or AI-relevant changed issues create one outbox event.
3. Unchanged issues do not create duplicate AI jobs.
4. The dispatcher creates an idempotent AI job.
5. The worker reads source data only from the CRD database.
6. The agent accepts a normalized object and has no database or ClickUp dependency.
7. Codex output is validated before persistence.
8. AI results are stored in the separate AI database.
9. FastAPI exposes compact and full AI result contracts.
10. React displays scores, findings, suggestions, stale state and failures safely.
11. Documentation-quality and technical-validation modes are clearly distinguished.
12. Existing dashboard APIs and metrics remain backward compatible.
13. Python tests, frontend tests and frontend build pass.
14. YAML inventories and API/database maps are updated.
15. The deterministic code graph is regenerated and architecture validation passes.
16. TERAG integration, if present, is used through its discovered repository contract.
17. No secret files or virtual environments are committed.

---

## 16. Codex execution directive

Before coding, Codex must produce a short implementation report containing:

```text
Prototype directory found:
customer-defect-agent (Copy)/

Prototype files reused:
...

YAML files consulted:
...

Graph files consulted:
...

TERAG implementation found at:
...

Owning modules:
...

Source database changes:
...

AI database changes:
...

Backend changes:
...

Frontend changes:
...

Tests to add:
...

Files explicitly out of scope:
...
```

Only after this report should implementation begin.
