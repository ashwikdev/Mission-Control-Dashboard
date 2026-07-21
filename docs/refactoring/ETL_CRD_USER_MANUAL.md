# `etl/CRD.py` user manual and safe split plan

## Purpose

`etl/CRD.py` is the stable executable wrapper for synchronizing one onboarded
ClickUp project into PostgreSQL. Focused modules now perform discovery,
extraction, normalization, persistence, and orchestration.

Direct invocation:

```bash
.venv/bin/python etl/CRD.py --project-id <project-uuid>
```

Options:

- `--allow-empty` permits an empty result to deactivate existing issues.
- `--no-json` disables the optional runtime JSON snapshot.

The backend starts this exact script through `backend/config.py` and
`backend/sync_service.py`. Therefore `etl/CRD.py` must remain as a compatibility
entry point after the split.

## End-to-end flow

```text
project UUID
  -> acquire PostgreSQL advisory lock
  -> load active project
  -> create sync_runs row
  -> discover ClickUp Lists and field mappings
  -> persist discovery state
  -> fetch Prod/UAT tasks per supported List
  -> merge duplicate task occurrences
  -> normalize records and calculate record hashes
  -> upsert issues, replace locations, snapshot changes
  -> deactivate unseen issues only after a complete List run
  -> finish success/partial/failure status
  -> optionally write JSON snapshot
  -> release advisory lock
```

## Responsibility map

| Area | Current functions | Dependency |
| --- | --- | --- |
| CLI/config | `parse_args`, module constants, `main` | `secrets_local.py` |
| Value normalization | time/text/status/parent/home-list helpers | ClickUp payloads |
| Locking/project lookup | lock helpers, `load_project`, `project_scope` | PostgreSQL |
| Sync lifecycle | `start_sync_run`, `finish_success`, `finish_failure` | `sync_runs`, `projects` |
| Discovery persistence | `save_discovery` | project list/mapping tables |
| Extraction | `custom_filter`, `fetch_option_tasks` | `ClickUpClient` |
| Deduplication | `merge_task`, mapping helpers | task/custom-field payloads |
| Transformation | `collect_records`, `record_hash` | discovered mappings |
| Issue persistence | count/upsert/location/snapshot helpers | issue tables |
| Orchestration | `run` | every area above |

## Data ownership

| Table | ETL action |
| --- | --- |
| `projects` | Reads scope; updates discovery and last-sync state |
| `project_lists` | Replaces/updates discovered List coverage |
| `project_field_mappings` | Upserts logical-to-ClickUp field mappings |
| `sync_runs` | Records start, outcome, counts, failures, and warnings |
| `issues` | Upserts current issue state; deactivates unseen records safely |
| `issue_locations` | Replaces all observed locations for each issue |
| `issue_snapshots` | Inserts a snapshot only when the record hash changed |

## Safety invariants

1. Only one sync per project runs at once; the advisory lock is always released.
2. An unknown or inactive project fails before ClickUp extraction.
3. Unsupported Lists are skipped and recorded rather than treated as valid.
4. A task appearing in several Lists becomes one issue with several locations.
5. The newest task payload wins while custom fields are merged across payloads.
6. A task seen as both Production and UAT retains its first environment and logs
   a warning.
7. Empty-result protection preserves existing data unless explicitly overridden.
8. Failed Lists cause a partial sync and prevent global deactivation of unseen
   issues.
9. Issue upserts, location replacement, snapshots, and deactivation share one
   transaction.
10. `record_hash` includes only fields that define a meaningful issue change.
11. Errors stored in PostgreSQL are safe/truncated messages, while full details
   stay in application logs.
12. Exit codes remain `0` success, `1` failure, and `2` already running.

## Implemented module layout

```text
etl/
|-- CRD.py                  # stable executable wrapper only
|-- config.py               # ETL settings from secrets_local
|-- normalization.py        # pure ClickUp value/record helpers
|-- extraction.py           # filtering, paging, merging, record collection
|-- discovery_store.py      # persist Lists and field mappings
|-- issue_store.py          # issue/location/snapshot persistence
|-- sync_store.py           # locks, project load, sync lifecycle state
`-- runner.py               # one-project orchestration
```

Avoid splitting every SQL statement into its own file. These seven files match
the operational stages and keep AI context small without hiding the workflow.

## Module responsibilities after the split

### `CRD.py`

- Parse CLI arguments or call a parser from `config.py`.
- Call `runner.run`.
- Preserve the existing CLI, exit codes, and script path.
- Contain no extraction or persistence logic.

### `config.py`

- Own `ALLOW_EMPTY_SYNC`, `WRITE_JSON_SNAPSHOT`, `JSON_OUTPUT_DIR`, and
  `INCLUDE_SUBTASKS`.
- Configure the ETL logger.
- Define CLI parsing without importing database code.

### `normalization.py`

- Own time, text, status, parent, home-list, custom-field, and hashing helpers.
- Remain pure: no network, filesystem, logging side effects, or SQL.

### `extraction.py`

- Build ClickUp custom-field filters.
- Page through List tasks.
- Merge duplicate task payloads and collect normalized issue records.
- Return records, occurrence count, and failed List details.
- Accept client/settings as arguments where practical for easy tests.

### `discovery_store.py`

- Persist List coverage and field mappings.
- Preserve its current transaction/commit semantics during the first move.
- Know PostgreSQL rows, not CLI arguments.

### `issue_store.py`

- Count existing reportable issues.
- Upsert issues and classify inserted/updated/unchanged results.
- Replace locations, insert changed snapshots, and deactivate unseen issues.
- Accept an existing cursor so the runner controls the transaction.

### `sync_store.py`

- Acquire/release project advisory locks.
- Load the active project and convert it to `Scope`.
- Start and finish `sync_runs` and update `projects` status.

### `runner.py`

- Express the end-to-end flow in one readable function.
- Own transaction boundaries and empty/partial-sync decisions.
- Coordinate stores and extraction; contain no long SQL strings.

## Completed extraction sequence

### Phase 0: characterization tests

Before movement, add tests for:

- Timestamp/text/status/parent/home-list normalization.
- Stable record hashing and exactly which fields affect it.
- Task merge precedence and custom-field merging.
- Multi-List deduplication and location aggregation.
- Production/UAT conflict behavior.
- Empty-result protection.
- Partial List failure preventing issue deactivation.
- Inserted/updated/unchanged classification.
- Lock contention returning exit code `2`.
- Success, partial, and failure lifecycle updates.

Use a fake ClickUp client for unit tests. Use a disposable PostgreSQL database
for persistence and transaction tests; SQL behavior cannot be proven with mocks
alone.

### Phase 1: pure helper extraction

Move normalization and hashing to `normalization.py`. Re-import their names into
`CRD.py` temporarily so existing tests remain valid. Run tests after each helper
group, not after the entire file is moved.

### Phase 2: extraction isolation

Move filter construction, paging, merging, and record collection to
`extraction.py`. Do not change payload shapes, pagination termination, option
ordering, or warning behavior in this phase.

### Phase 3: persistence isolation

1. Move discovery SQL to `discovery_store.py`.
2. Move issue/location/snapshot SQL to `issue_store.py`.
3. Move locks and lifecycle SQL to `sync_store.py`.

Copy SQL verbatim first. Improve queries only in later, separately tested work.
Keep cursor/connection ownership explicit to avoid accidental commits.

### Phase 4: orchestration extraction

Move `run` to `runner.py`, preserving the order of operations and `try/finally`
lock release. Reduce `CRD.py` to the stable wrapper last.

### Phase 5: optional type tightening

After behavior is stable, introduce typed records/dataclasses or `TypedDict`s.
Do not combine this with module movement because type-driven payload changes can
hide regressions.

## Verification gate after every phase

```bash
.venv/bin/python -m compileall -q backend etl tests
.venv/bin/python -m pytest -q
.venv/bin/python etl/CRD.py --help
cd frontend && npm test && npm run build
```

For integration verification, run one known development project and compare:

- Process exit code and log milestones.
- `sync_runs` status and all counters.
- Active issue counts by environment.
- Inserted/updated/unchanged/deactivated counts.
- Location and snapshot counts.
- API metrics and issue detail before versus after.

Never use a production project as the first post-split sync.

## AI navigation rule

For a normalization change, load only `normalization.py` and its tests. For a
ClickUp fetch change, load `extraction.py`, `backend/clickup_service.py`, and the
relevant tests. For a database change, load one store, the migration/schema, and
`runner.py` only when transaction behavior is involved.
