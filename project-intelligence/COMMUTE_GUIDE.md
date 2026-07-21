# Mission Control: What We Built, Why, and What Comes Next

## The short version

Mission Control works, but important responsibilities are concentrated in a few
large files. The frontend also has to repair inconsistent backend responses at
runtime. That makes every new feature or bug fix riskier than it should be.

We are changing the development approach in six phases:

1. Map the existing system.
2. Establish stable contracts.
3. Separate ETL and backend capabilities.
4. Organize the frontend by feature and create a design system.
5. Add semantic search for code and project knowledge.
6. Enforce the architecture and contracts in CI.

Phase 1 is complete. We now have a deterministic, regeneratable map of the
repository. No runtime behavior was changed.

---

## Why are we doing this?

The current application has three main structural risks.

### 1. Large files own too many responsibilities

`backend/main.py` is responsible for API routes, validation, SQL queries,
metrics, issue transformation, project operations, and error handling.

`etl/CRD.py` handles ClickUp extraction, normalization, persistence, locking,
snapshots, and synchronization reporting.

When one file owns this much behavior, a small change can affect several parts
of the application unexpectedly.

### 2. API contracts are not strictly enforced

The frontend currently supplies defaults for missing project fields, metrics,
locations, parents, and subtasks. This prevents some browser crashes, but it can
also hide an incorrect backend response.

For example, a missing `subtasks` array should be detected by a contract test
before deployment—not repaired after the browser receives it.

### 3. We have been fixing symptoms file by file

The repository contains patch files, backup modules, and one-off repair scripts.
These were useful while the product was evolving quickly, but repeated patches
make it harder to understand which implementation is authoritative.

The new principle is:

> Find the capability that owns the problem, inspect its dependencies and
> contract, and change the smallest complete architectural unit.

---

## What did Phase 1 do?

Phase 1 created the **Project Intelligence Map** under `project-intelligence/`.

It has two parts.

### Human-maintained architecture metadata

- `architecture.yaml` defines the frontend, backend, ETL, database, and test
  layers, including allowed dependencies.
- `modules.yaml` records capability ownership: projects, issues, metrics, sync,
  ClickUp, persistence, shared frontend, and design system.
- `api-contracts.yaml` inventories the 14 existing backend endpoints and their
  intended response types.
- `database-map.yaml` inventories the seven application tables and their
  relationships.

These files explain the intended architecture—the information source-code
scanning cannot infer reliably.

### Automatically generated repository intelligence

The scanners inspect Python through its AST, TypeScript/TSX through the
TypeScript Compiler API, and SQL through a lightweight schema scanner.

They generate:

- `code-graph.json` — files, symbols, routes, tables, and dependency edges.
- `code-graph.mmd` — a Mermaid overview for humans.
- `symbols.json` — functions, classes, components, hooks, and types.
- `routes.json` — backend routes, frontend routes, and frontend API requests.
- `component-tree.json` — React component render relationships.
- `database-inventory.json` — SQL tables, indexes, and references.
- `impact-index.json` — reverse dependencies for change-impact analysis.
- `PROJECT_INTELLIGENCE_REPORT.md` — a concise repository health report.

The current map contains:

- 54 files
- 383 symbols
- 14 backend API routes
- 11 frontend API request paths
- 7 database tables
- 2,306 dependency relationships

The generator is deterministic: running it twice against unchanged code
produces identical output. This will eventually allow CI to detect a stale map.

---

## How will this help us make changes?

Before Phase 1, a request such as “add severity filtering” could lead us to
search for filenames and patch whichever files looked relevant.

The new workflow is:

```text
Change request
    ↓
Classify the capability and affected layers
    ↓
Use the graph and impact index to find owners and dependents
    ↓
Confirm or define the API/domain contract
    ↓
Implement the smallest complete cross-layer change
    ↓
Run contract, integration, and regression tests
    ↓
Regenerate and validate the intelligence map
```

This should answer questions such as:

- Which frontend code calls this API route?
- Which function reads or writes this table?
- Which components depend on this type or hook?
- If we replace this module, what must be tested?
- Is a dependency crossing a forbidden architectural boundary?

The first validation found no forbidden layer dependencies and no mismatch
between the documented routes/tables and the scanned repository.

---

## What needs to happen next?

### Phase 2 — Stable contracts

This is the recommended next step and the most important safety improvement.

We should:

1. Define canonical backend response models for projects, issues, metrics,
   metadata, and refresh status.
2. Validate every FastAPI response against those models.
3. Export OpenAPI and derive or verify the matching TypeScript types.
4. Add contract tests for required fields, nullability, arrays, enums, and error
   responses.
5. Gradually remove frontend fallback logic that masks invalid responses.

Why first? Refactoring without stable contracts could accidentally change what
the frontend receives. Contracts let us reorganize internals while preserving
observable behavior.

### Phase 3 — Separate ETL and backend capabilities

After contracts are protected, split the large modules.

Backend target areas:

- projects
- issues
- metrics
- sync
- core configuration/database/error handling

ETL target areas:

- ClickUp client and discovery
- field mapping
- task fetching
- normalization and issue classification
- repositories and transactions
- sync orchestration

This should be done capability by capability, with tests before each move. We
should not rewrite the entire application in one large change.

### Phase 4 — Frontend feature modules and design system

Once contracts are stable, organize frontend code into project, overview,
issues, metrics, and sync features. Shared visual primitives and design tokens
should move into a small design system.

This makes visual customization and feature work more predictable without
duplicating components or styles for each client.

### Phase 5 — Semantic search

Only after the deterministic graph is trustworthy should we add embeddings or a
vector index for source code, requirements, defect explanations, and decisions.

The graph answers exact dependency questions. Semantic search answers conceptual
questions. We need both, but semantic similarity must not replace architectural
ownership.

The first Phase 5 foundation is now implemented as TERAG: local BM25 retrieval,
capability ownership, and graph-neighbor expansion produce bounded context packs
without an external service. Embeddings remain an optional later scoring layer.

### Phase 6 — CI enforcement

Finally, CI should verify:

- generated intelligence is current
- no forbidden layer dependency exists
- backend schemas and OpenAPI agree
- frontend types compile
- migrations are valid
- contract, integration, and regression tests pass

---

## What has not changed yet?

Phase 1 did **not** change:

- API behavior
- database data or schema
- ClickUp synchronization behavior
- frontend rendering
- project onboarding
- issue filtering or metrics calculations

It added visibility and guardrails before structural changes begin.

---

## Safety and rollback

The current Git checkpoints are:

- `b2876f0` — V4 before Project Intelligence work
- `11f1f3d` — completed Phase 1 implementation

Future phases should remain in separate, focused commits. If a phase introduces
a problem, we can revert that phase without discarding the V4 baseline.

`secrets.local` remains a local, uncommitted modification and was not included
in either checkpoint.

---

## The main takeaway

Phase 1 did not make Mission Control more complicated. It made the existing
complexity visible.

The graph gives us control over change impact. Contracts will give us safety.
Capability modules will make the system easier to extend. A design system will
make client customization faster. Semantic search will later make the project
easier for humans and AI assistants to navigate.

The immediate next action is Phase 2: define and enforce stable API contracts
before refactoring the large runtime modules.
