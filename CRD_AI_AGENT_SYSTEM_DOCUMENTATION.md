# Mission Control CRD AI Agent System Documentation

## 1. Document purpose

This document explains the production AI analysis capability for Customer Reported Defects after it is integrated into Mission Control.

It is intended for:

- Developers.
- Backend and frontend maintainers.
- Data and ETL maintainers.
- QA engineers.
- System operators.
- Future AI-agent implementers.

It documents the system after ClickUp data has already been extracted by the CRD ETL.

---

## 2. System objective

The capability evaluates the quality and completeness of existing RCA, Corrective Action and Preventive Action documentation.

It may generate:

- A task summary.
- RCA quality score and assessment.
- CA quality score and assessment.
- PA quality score and assessment.
- Overall documentation score.
- Confidence values.
- Strengths.
- Weaknesses.
- Missing investigation information.
- Improved wording or placeholder templates.
- Cross-field consistency findings.
- Suggested regression tests.

The initial capability does not prove that a documented root cause is technically correct. It analyzes the evidence stored in the source issue record.

---

## 3. Architectural principles

### 3.1 One ClickUp reader

Only the ETL reads ClickUp.

```text
ClickUp -> etl/CRD.py
```

The AI worker and agent do not call ClickUp.

### 3.2 Two data stores

```text
crd_dashboard
  Source-of-truth issue data from ClickUp

crd_ai
  Generated AI jobs, runs, scores, insights and reviews
```

The source database remains authoritative for the current task fields.

The AI database remains authoritative for generated analysis history.

### 3.3 Agent isolation

The agent package has one logical role:

```text
normalized issue context -> structured AI result
```

It does not know how the issue was fetched or where the result will be stored.

### 3.4 API-only frontend access

React never connects directly to PostgreSQL and never invokes Codex.

```text
React -> FastAPI -> source and AI repositories
```

---

## 4. Complete production data flow

```mermaid
flowchart LR
    CU[ClickUp]
    ETL[CRD ETL]
    SRC[(CRD Source DB)]
    OUTBOX[Analysis Outbox]
    DISPATCH[Outbox Dispatcher]
    AIDB[(AI DB)]
    WORKER[AI Worker]
    AGENT[Codex Agent]
    API[FastAPI]
    UI[React UI]

    CU --> ETL
    ETL --> SRC
    ETL --> OUTBOX
    OUTBOX --> DISPATCH
    DISPATCH --> AIDB
    AIDB --> WORKER
    WORKER --> SRC
    WORKER --> AGENT
    AGENT --> WORKER
    WORKER --> AIDB
    SRC --> API
    AIDB --> API
    API --> UI
```

---

## 5. Component responsibilities

## 5.1 `etl/CRD.py`

Responsibilities:

- Discover configured ClickUp scope.
- Pull relevant tasks.
- Normalize custom fields.
- Classify Production and UAT issues.
- Persist canonical issue data.
- Store raw task JSON for audit and future fields.
- Compute the AI source hash.
- Create an outbox event when AI-relevant source data changes.

Not responsible for:

- Calling Codex.
- Creating prompts.
- Generating scores.
- Storing generated analysis.

## 5.2 Source database

Responsibilities:

- Store current issue state.
- Support dashboard metrics and filtering.
- Store the current `ai_source_hash`.
- Store pending analysis outbox events.

## 5.3 Outbox dispatcher

Responsibilities:

- Observe pending source-database events.
- Create idempotent jobs in the AI database.
- Mark transferred events complete.
- Retry safely after transient failure.

## 5.4 AI worker

Responsibilities:

- Claim queued jobs.
- Read a normalized issue context from the source database.
- Verify source version.
- Call the agent.
- Validate the result.
- Store analysis transactionally.
- Record terminal success or failure.

## 5.5 Agent package

Responsibilities:

- Validate input context.
- Run deterministic documentation scoring.
- Build a constrained Codex prompt.
- Invoke Codex in read-only mode.
- Parse JSON output.
- Validate the final Pydantic result.

Not responsible for:

- ClickUp API access.
- Database connections.
- Job claiming.
- HTTP routes.
- React state.

## 5.6 AI database

Responsibilities:

- Store jobs and immutable runs.
- Store context snapshots.
- Store separate RCA, CA and PA assessments.
- Store overall analysis insights.
- Store model, prompt and rubric versions.
- Store review decisions.

## 5.7 FastAPI

Responsibilities:

- Return current source issue data.
- Return compact AI status in issue lists.
- Return full AI analysis in issue detail.
- Create manual analysis jobs.
- Receive human review decisions.
- Calculate whether an analysis is stale.

## 5.8 React frontend

Responsibilities:

- Display AI availability and progress.
- Display overall and field-level scores.
- Display strengths, gaps and suggestions.
- Distinguish stale results from current results.
- Allow manual reanalysis.
- Allow review actions when enabled.

---

## 6. Source issue context

The minimum source context used by the agent is:

```json
{
  "project_id": 12,
  "task_id": "86d3df1ph",
  "custom_id": "NG-9191",
  "title": "Comments not displaying properly",
  "description": "...",
  "environment": "production",
  "status": "done",
  "priority": "normal",
  "rca": "...",
  "ca": "...",
  "pa": "...",
  "location": {
    "space": "NVT Groups",
    "folder": "NVT Teacher",
    "list": "List"
  },
  "supporting_fields": {}
}
```

The first version should not pass every raw custom field to Codex. Use an allowlist for fields with meaningful defect context, such as:

```text
severity
component
issue type
environment
downtime
acceptance criteria
test case link
```

This controls token usage and reduces irrelevant context.

---

## 7. AI source hash and change detection

The source hash determines whether an existing AI result still matches the issue.

Recommended hash inputs:

```text
title
description
environment
status
priority
RCA text
CA text
PA text
selected supporting fields
```

Do not include:

```text
last sync time
last seen time
database row IDs
AI score
AI review state
```

### 7.1 New issue

```text
No previous hash
  -> persist issue
  -> create outbox event
  -> queue analysis
```

### 7.2 Changed issue

```text
Old hash != new hash
  -> persist new source state
  -> create outbox event
  -> queue new analysis
  -> old AI result becomes stale
```

### 7.3 Unchanged issue

```text
Old hash == new hash
  -> update normal sync metadata
  -> do not create a new AI event
```

---

## 8. Automatic analysis lifecycle

```mermaid
sequenceDiagram
    participant ETL
    participant SourceDB
    participant Dispatcher
    participant AIDB
    participant Worker
    participant Agent

    ETL->>SourceDB: Upsert normalized issue
    ETL->>ETL: Calculate source hash

    alt New or changed source hash
        ETL->>SourceDB: Insert outbox event
    end

    Dispatcher->>SourceDB: Claim pending event
    Dispatcher->>AIDB: Create idempotent analysis job
    Dispatcher->>SourceDB: Mark event completed

    Worker->>AIDB: Claim queued job
    Worker->>SourceDB: Read issue context
    Worker->>Agent: analyze_issue(context)
    Agent-->>Worker: Structured result
    Worker->>AIDB: Save assessments and insights
    Worker->>AIDB: Complete run and job
```

---

## 9. Manual analysis lifecycle

A user may request a new run from the issue detail UI.

```text
User selects Run AI analysis
  -> React POSTs to FastAPI
  -> FastAPI validates project and task
  -> FastAPI creates an AI job
  -> FastAPI returns 202 Accepted
  -> React polls run status
  -> worker processes job
  -> React loads completed result
```

The HTTP request does not wait for Codex.

Manual run endpoint:

```http
POST /api/projects/{project_id}/issues/{task_id}/ai-runs
```

Typical reasons:

- Previous analysis failed.
- A new model version is available.
- Prompt or rubric changed.
- Reviewer requests another assessment.
- An administrator forces reprocessing.

---

## 10. Job and run states

### 10.1 Job states

```text
queued
claimed
completed
failed
cancelled
```

### 10.2 Run states

```text
collecting_context
scoring
generating
validating
completed
failed
cancelled
```

### 10.3 Review states

```text
unreviewed
accepted
accepted_with_edits
partially_accepted
rejected
```

Execution state and review state are separate.

---

## 11. Agent scoring model

Store these values independently:

```text
RCA score
CA score
PA score
Overall score
Confidence
Applicability
```

A score measures documentation quality.

Confidence measures how strongly the model supports its assessment from the supplied context.

Example:

```text
RCA score: 38
Confidence: 92%
```

Meaning:

> The agent is highly confident that the documented RCA is weak.

### 11.1 Missing fields

A missing required field receives:

```json
{
  "applicable": true,
  "score": 0,
  "rating": "missing"
}
```

### 11.2 Not-applicable fields

A legitimately inapplicable field receives:

```json
{
  "applicable": false,
  "score": null,
  "rating": "not_applicable"
}
```

The frontend displays `N/A`, not `0`.

---

## 12. Prompt behavior and evidence limits

The agent must follow these rules:

1. Evaluate RCA, CA and PA separately.
2. Do not state that a cause is technically verified without technical evidence.
3. Do not fabricate source files, functions, commits, logs or tests.
4. Use direct investigation questions when information is missing.
5. Improve existing wording without changing known facts.
6. Use placeholders for unknown information.
7. Return structured JSON only.
8. Validate all output before persistence.

Suggested placeholders:

```text
[affected component]
[verified technical cause]
[supporting evidence]
[corrective change]
[preventive control]
[verification method]
```

---

## 13. Repository intelligence, graphs, YAML and TERAG

The current documentation-quality mode does not require repository code.

A later code-evidence mode can use repository intelligence.

### 13.1 Deterministic authority

```text
PROJECT_TREE.md
project-intelligence/architecture.yaml
project-intelligence/modules.yaml
project-intelligence/api-contracts.yaml
project-intelligence/database-map.yaml
project-intelligence/generated/code-graph.json
project-intelligence/generated/impact-index.json
```

These identify ownership and dependency paths.

### 13.2 Semantic retrieval

TERAG is the repository-defined semantic/context retrieval capability.

It must be discovered from the repository and used through its existing contract.

TERAG may help find conceptually relevant:

- Source symbols.
- Tests.
- Architecture decisions.
- Previous defect implementations.
- API or database contracts.

TERAG does not override:

- YAML architecture rules.
- Graph dependencies.
- Permission manifests.
- Repository allowlists.
- Human approval gates.

### 13.3 Retrieval order

```text
Task context
  -> module classification
  -> YAML ownership
  -> graph impact selection
  -> TERAG semantic retrieval
  -> exact source symbols
  -> adjacent tests
```

### 13.4 Evidence manifest

Repository-aware analysis must store:

```json
{
  "commit": "abc123",
  "files_considered": 18,
  "files_loaded": [],
  "symbols_loaded": [],
  "graph_nodes": [],
  "terag_result_ids": [],
  "retrieval_reasons": [],
  "context_token_count": 0
}
```

The UI must label analysis modes clearly:

```text
Documentation assessment
Repository-informed assessment
Technically validated assessment
```

Do not use the third label unless tests, logs, runtime evidence or equivalent validation were actually reviewed.

---

## 14. API reference

## 14.1 Compact issue AI summary

Included in issue list response:

```json
{
  "ai": {
    "status": "completed",
    "overall_score": 76,
    "stale": false,
    "completed_at": "2026-07-21T10:31:42+05:30"
  }
}
```

## 14.2 Get latest issue AI result

```http
GET /api/projects/{project_id}/issues/{task_id}/ai
```

Response includes:

- Run identity.
- Source hash.
- Stale state.
- Scores.
- Confidence.
- Field assessments.
- Overall insights.
- Review state.
- Model, prompt and rubric versions.

## 14.3 Start manual analysis

```http
POST /api/projects/{project_id}/issues/{task_id}/ai-runs
```

Response:

```http
202 Accepted
```

```json
{
  "run_id": "...",
  "status": "queued"
}
```

## 14.4 Get run

```http
GET /api/ai-runs/{run_id}
```

## 14.5 Review run

```http
POST /api/ai-runs/{run_id}/review
```

Example:

```json
{
  "decision": "accepted_with_edits",
  "approved_rca": "...",
  "approved_ca": "...",
  "approved_pa": "...",
  "review_notes": "..."
}
```

---

## 15. Frontend behavior

## 15.1 Issue card

Compact states:

```text
Not analyzed
Queued
Analyzing
AI 76
Stale
Failed
```

## 15.2 Issue detail

The AI panel displays:

- Overall score and confidence.
- Analysis mode and limitation.
- Current source hash state.
- RCA assessment.
- CA assessment.
- PA assessment.
- Suggested improvements.
- Missing questions.
- Cross-field findings.
- Recommended tests.
- Review actions.

## 15.3 Loading and errors

The panel must support:

```text
No analysis exists
Analysis queued
Analysis running
Analysis completed
Analysis stale
Analysis failed
Backend unavailable
AI database unavailable
```

The existing issue detail must remain usable when the AI subsystem is unavailable.

---

## 16. Database ownership and access

### 16.1 ETL account

```text
crd_dashboard: read/write
crd_ai: no access required
ClickUp token: required
Codex: no access required
```

### 16.2 Dispatcher account

```text
crd_dashboard: read/update outbox
crd_ai: insert jobs
ClickUp: no access
Codex: no access
```

### 16.3 Worker account

```text
crd_dashboard: read-only issue context
crd_ai: read/write jobs and runs
ClickUp: no access
Codex: required
```

### 16.4 FastAPI account

```text
crd_dashboard: normal application access
crd_ai: read results, create manual jobs, write reviews
ClickUp: existing backend permissions only where already required
Codex: no direct access
```

### 16.5 Frontend

```text
PostgreSQL: no access
ClickUp: no access
Codex: no access
```

---

## 17. Security rules

- Never expose provider credentials to the browser.
- Never store active secrets in the repository.
- Never copy the prototype `.env`.
- Do not commit `.venv`.
- Keep Codex sandbox read-only for documentation analysis.
- Store only final structured assessments, not hidden chain-of-thought.
- Sanitize model and subprocess errors before returning them through the API.
- Use project-scoped queries for every task result.
- Record model, prompt and rubric versions for auditability.
- Do not let TERAG or model prompts access forbidden paths.
- Block `.env`, secret files, private keys and credential stores from repository retrieval.

---

## 18. Failure handling

## 18.1 ETL failure

Behavior:

- Keep the last successful source data.
- Do not create analysis events for uncommitted source changes.
- Record sync failure normally.

## 18.2 Dispatcher failure

Behavior:

- Leave or return outbox event to retryable state.
- Job uniqueness prevents duplicates.
- Record attempt count and error.

## 18.3 Worker failure

Behavior:

- Mark run and job failed.
- Keep prior successful analysis available.
- Return a safe user-facing error state.
- Allow manual retry.

## 18.4 Invalid AI output

Behavior:

- Do not partially store assessments.
- Save `AI_OUTPUT_INVALID`.
- Preserve provider response only in restricted diagnostic logging if policy allows.
- Do not display unvalidated generated text.

## 18.5 AI database unavailable

Behavior:

- Normal issue and metric APIs continue working.
- AI endpoints return a stable availability error.
- Frontend displays AI unavailable without breaking issue detail.

## 18.6 Source changed during analysis

Before persisting final results, compare the run source hash to the current issue hash.

Options:

```text
Store run as completed but stale
or
Cancel/supersede and queue the new source version
```

The selected policy must be documented and tested.

---

## 19. Observability

Recommended metrics:

```text
analysis_jobs_queued
analysis_jobs_completed
analysis_jobs_failed
analysis_job_duration_seconds
analysis_provider_duration_seconds
analysis_invalid_output_count
analysis_stale_result_count
analysis_manual_request_count
analysis_auto_request_count
analysis_input_tokens
analysis_output_tokens
analysis_average_rca_score
analysis_average_ca_score
analysis_average_pa_score
```

Recommended log fields:

```text
run_id
job_id
project_id
task_id
source_hash
trigger_type
model
prompt_version
rubric_version
status
duration_ms
error_code
```

Do not log full secrets or unredacted credential-bearing payloads.

---

## 20. Operating procedures

## 20.1 Start normal application

Continue using the repository's normal startup workflow.

## 20.2 Start dispatcher

Example module entry point:

```bash
python -m backend.workers.outbox_dispatcher
```

## 20.3 Start AI worker

Example module entry point:

```bash
python -m backend.workers.ai_analysis_worker
```

Worker and dispatcher should eventually be managed by the production process supervisor used by the application.

## 20.4 Verify pipeline

1. Run ETL on a test project.
2. Confirm source issue has `ai_source_hash`.
3. Confirm an outbox event exists.
4. Confirm a job appears in `crd_ai.analysis_jobs`.
5. Confirm worker claims it.
6. Confirm one analysis run completes.
7. Confirm three field-assessment rows exist where applicable.
8. Confirm API returns the result.
9. Confirm React displays it.
10. Run ETL again without changes and confirm no duplicate job appears.

---

## 21. Testing and release checklist

### Before merge

- Source migration passes.
- AI database schema passes verification.
- Agent unit tests pass.
- Worker integration tests pass.
- FastAPI contract tests pass.
- Frontend tests pass.
- Frontend build passes.
- Architecture YAML updated.
- API contract YAML updated.
- Database map YAML updated.
- Agent capability and tool-permission YAML updated when present.
- Code graph regenerated.
- TERAG index refreshed when repository policy requires it.
- No `.env`, `.venv`, cache or generated secret artifacts added.

### Before deployment

- Source and AI database backups available.
- Migrations reviewed.
- Worker concurrency configured.
- Provider access tested.
- Codex sandbox verified as read-only.
- Health endpoints verified.
- One test issue completes end to end.
- AI subsystem failure does not break the dashboard.

---

## 22. Data retention and versioning

Keep immutable run history long enough to support:

- Audit.
- Prompt comparison.
- Rubric comparison.
- Model evaluation.
- Reviewer feedback analysis.

Every run records:

```text
source hash
model provider
model name
model version
prompt version
rubric version
context snapshot
created time
completed time
review state
```

Do not overwrite an old completed run when the task changes. Create a new run.

---

## 23. Future capability levels

### Level 1: Documentation assessment

Inputs:

- Stored issue fields.

Outputs:

- RCA/CA/PA documentation scores and suggestions.

Permissions:

- No repository writes.
- No ClickUp writes.

### Level 2: Repository-informed analysis

Inputs:

- Stored issue fields.
- YAML ownership.
- Graph dependencies.
- TERAG-selected code context.
- Read-only Bitbucket metadata.

Outputs:

- Candidate modules and evidence-linked hypotheses.

### Level 3: Patch proposal

Outputs:

- Proposed diff in isolated workspace.
- Test plan.
- Test results.

Permissions:

- No push without approval.

### Level 4: Branch or pull request

Permissions:

- Explicit human approval.
- Scoped repository integration.
- No direct protected-branch push.

These levels must not be collapsed into one unrestricted agent.

---

## 24. Troubleshooting guide

### No AI result appears

Check:

1. Source issue has `ai_source_hash`.
2. Outbox event exists.
3. Dispatcher is running.
4. AI job was created.
5. Worker is running.
6. Job is not failed.
7. FastAPI AI database configuration is valid.
8. Frontend called the project-scoped AI endpoint.

### Duplicate analyses appear

Check:

- Source hash stability.
- Outbox uniqueness constraint.
- Job uniqueness constraint.
- Trigger type behavior.
- Whether manual force runs intentionally bypass deduplication.

### Analysis is always stale

Check:

- The ETL and API use the same canonical hash algorithm.
- Hash does not include volatile timestamps.
- Unicode and whitespace normalization are consistent.
- Supporting-field ordering is stable.

### Codex returns invalid output

Check:

- JSON schema compatibility.
- Prompt version.
- Pydantic model version.
- Codex command availability.
- Timeout.
- Model configuration.

### Frontend issue drawer crashes

Check:

- AI properties are optional in source issue types.
- Empty AI state is handled.
- `fields.rca`, `fields.ca` and `fields.pa` are guarded.
- Contract tests cover no-analysis and failed-analysis states.

---

## 25. Glossary

**CRD**  
Customer Reported Defect.

**RCA**  
Root Cause Analysis.

**CA**  
Corrective Action.

**PA**  
Preventive Action.

**Source database**  
The PostgreSQL database populated by `etl/CRD.py` and used by the normal dashboard.

**AI database**  
The separate PostgreSQL database containing generated analysis data.

**Source hash**  
A deterministic signature of AI-relevant source fields.

**Outbox**  
A source-database table that records durable events for downstream processing.

**Job**  
A queued request to analyze one issue source version.

**Run**  
One immutable execution of the agent for a job.

**Stale result**  
An AI result whose source hash no longer matches the current issue.

**Project Intelligence Map**  
The deterministic graph and YAML metadata describing repository architecture and dependencies.

**TERAG**  
The repository-defined retrieval capability used to obtain semantically relevant context. Its exact implementation and contract must be discovered from the repository.

---

## 26. System summary

```text
1. CRD.py extracts all required task fields from ClickUp.
2. CRD.py stores them in the source database.
3. CRD.py computes the AI source hash.
4. New or changed issues create an outbox event.
5. The dispatcher creates a job in the separate AI database.
6. The worker reads the prepared source issue.
7. The worker calls the database-independent agent package.
8. Codex generates a validated structured assessment.
9. The worker stores the result in the AI database.
10. FastAPI reads source and AI data.
11. React displays compact status and full analysis.
12. Changed source data makes old results stale and triggers a new run.
```

This architecture preserves the existing Mission Control pipeline while adding an independently operated, auditable and replaceable AI analysis capability.
