# Mission Control migration file manifest

This is the lean file set to carry into the next development stage. It reflects
the active path: React frontend -> FastAPI backend -> PostgreSQL, with refreshes
executed by `etl/CRD.py`.

## Keep: application source and configuration

### Repository root

- `.gitignore`
- `README_VERSION_4.md` (rename to `README.md` after migration)
- `requirements.txt`
- `secrets_local.example.py`

`secrets_local.py` is required on each runtime machine, but it contains real
credentials. Keep it local and ignored; never copy it into a migration bundle
or commit it.

### Backend

- `backend/__init__.py`
- `backend/main.py`
- `backend/config.py`
- `backend/database.py`
- `backend/errors.py`
- `backend/clickup_service.py`
- `backend/sync_service.py`
- `backend/ai_database.py`
- `backend/source_database.py`
- `backend/routes/ai.py`
- `backend/repositories/`
- `backend/workers/`

### AI agent

- `agent/` - database-independent contracts, scoring, prompt, and Codex provider

### ETL and synchronization

- `etl/__init__.py`
- `etl/CRD.py`
- `etl/config.py`
- `etl/normalization.py`
- `etl/extraction.py`
- `etl/discovery_store.py`
- `etl/issue_store.py`
- `etl/sync_store.py`
- `etl/runner.py`

`etl/CRD.py` remains the authoritative executable wrapper. The backend points to
it through `backend/config.py`; its implementation is owned by the focused ETL
modules above.

### Database migration

- `sql/migrations/004_multi_project.sql`
- `sql/verify_v4.sql`
- `sql/rollback_notes.md`
- `sql/migrations/005_source_ai_outbox.sql`
- `sql/ai/001_ai_schema.sql`
- `sql/ai/verify_ai_schema.sql`

Keep `backend/current_schema.sql` temporarily as the pre-V4 schema reference.
It is older than the active V4 migration and should eventually be replaced by
one canonical fresh-install schema or a complete ordered migration chain.

### Frontend build configuration

- `frontend/.env.example`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/index.html`
- `frontend/eslint.config.js`
- `frontend/tsconfig.json`
- `frontend/tsconfig.app.json`
- `frontend/tsconfig.node.json`
- `frontend/vite.config.ts`

### Frontend application source

- `frontend/src/main.tsx`
- `frontend/src/App.tsx`
- `frontend/src/styles.css`
- `frontend/src/styles/00-tokens-base.css`
- `frontend/src/styles/10-shell-controls.css`
- `frontend/src/styles/20-period-metrics.css`
- `frontend/src/styles/30-issues.css`
- `frontend/src/styles/40-drawer-feedback.css`
- `frontend/src/styles/50-responsive.css`
- `frontend/src/styles/60-projects-v4.css`
- `frontend/src/styles/70-responsive-v4.css`
- `frontend/src/styles/35-ai-analysis.css`
- `frontend/src/vite-env.d.ts`
- `frontend/src/api/client.ts`
- `frontend/src/api/crd.ts`
- `frontend/src/api/ai.ts`
- `frontend/src/types/ai.ts`
- `frontend/src/components/ai/`
- `frontend/src/components/ActionPresenceIndicator.tsx`
- `frontend/src/components/AppErrorBoundary.tsx`
- `frontend/src/components/AppShell.tsx`
- `frontend/src/components/Badge.tsx`
- `frontend/src/components/DataReadinessBanner.tsx`
- `frontend/src/components/EnvironmentMetricCard.tsx`
- `frontend/src/components/ErrorState.tsx`
- `frontend/src/components/IssueCard.tsx`
- `frontend/src/components/IssueDetailDrawer.tsx`
- `frontend/src/components/IssueFiltersPanel.tsx`
- `frontend/src/components/LoadingStates.tsx`
- `frontend/src/components/Pagination.tsx`
- `frontend/src/components/ProjectSidebar.tsx`
- `frontend/src/components/RefreshButton.tsx`
- `frontend/src/components/WeekSelector.tsx`
- `frontend/src/context/ProjectsContext.tsx`
- `frontend/src/hooks/useDebouncedValue.ts`
- `frontend/src/hooks/useIssueFilters.ts`
- `frontend/src/hooks/usePeriodParams.ts`
- `frontend/src/pages/IssuesPage.tsx`
- `frontend/src/pages/NotFoundPage.tsx`
- `frontend/src/pages/OverviewPage.tsx`
- `frontend/src/types/api.ts`
- `frontend/src/utils/date.ts`
- `frontend/src/utils/format.ts`

## Keep: tests

- `tests/test_contract_helpers.py`
- `tests/test_etl_helpers.py`
- `tests/test_terag.py`
- `tests/test_ai_analysis.py`
- `tests/test_module_boundaries.py`
- `frontend/src/test-setup.ts`
- `frontend/src/api/crd.test.ts`
- `frontend/src/components/ActionPresenceIndicator.test.tsx`
- `frontend/src/utils/date.test.ts`

## Keep for the next development stage, not for runtime deployment

The project-intelligence metadata and scanners describe the intended
architecture and the Phase 2+ roadmap. Keep these in the development repository:

- `AGENTS.md`
- `terag`
- `project-intelligence/README.md`
- `project-intelligence/TERAG_WORKFLOW.md`
- `project-intelligence/COMMUTE_GUIDE.md`
- `project-intelligence/terag-config.json`
- `project-intelligence/architecture.yaml`
- `project-intelligence/modules.yaml`
- `project-intelligence/api-contracts.yaml`
- `project-intelligence/database-map.yaml`
- `project-intelligence/scripts/build_graph.py`
- `project-intelligence/scripts/scan_python.py`
- `project-intelligence/scripts/scan_sql.py`
- `project-intelligence/scripts/scan_typescript.ts`
- `project-intelligence/scripts/terag.py`
- `project-intelligence/scripts/validate_architecture.py`
- `tests/test_terag.py`

The files under `project-intelligence/generated/` are reproducible. Retain them
only if architecture-map diffs are part of the development review workflow.

Keep these rollout references until the V4 migration is complete, then archive
them outside the active source tree:

- `docs/FRONTEND_VERSION_4_INTEGRATION.md`
- `docs/VERSION_4_COMMIT_GUIDE.md`

## Remove from the active tree or archive

### Reinstallable/generated directories

- `frontend/node_modules/` - reinstall with `npm ci`; currently 13,149 files are tracked
- `frontend/dist/` - generated by `npm run build`
- `__pycache__/`, `backend/__pycache__/`, and `project-intelligence/scripts/__pycache__/`
- `snapshots/` - runtime output
- `project-intelligence/generated/` - regeneratable, subject to the review-workflow note above

### Superseded source and backup copies

- `CRD_3.1.py`
- `CRD_3.2.py`
- `backend/mainv1.py`
- `backend/main_py_backup_v3.py`
- `backend/main.py.before_issue_detail_fix`
- `frontend/src/api/crd.ts.before_issue_detail_fix`
- `frontend/src/components/IssueDetailDrawer.tsx.before_issue_detail_fix`
- `frontend/src/types/api.ts.before_issue_detail_fix`

### Reference-only prototype

- `customer-defect-agent (Copy)/` - retain outside the runtime bundle only as a
  temporary reference; TERAG and architecture scanners intentionally exclude it

### One-off repair artifacts

- `fix_issue_detail_contract.py`
- `make_issue_subtasks_patch.sh`
- `frontend_v4.patch`
- `issue_detail_contract_fix.patch`
- `issue_subtasks_fix.patch`

The fixes represented by these artifacts are already present in the canonical
source files and preserved in Git history.

### Generated reports and logs

- `clickup_web_issues_report.json`
- `nvt_groups_crd_report.json`
- `crd_sync.log`
- `field_audit_output/`

Keep `field_audit.py` only if field discovery is still an operator workflow;
otherwise archive it together with its output.

### Historical documentation and manifests

- `FILE_MANIFEST.txt` - contains obsolete `/mnt/data/CRD_V4` artifact paths
- `BUILD_VALIDATION.md` - historical artifact-environment result
- `CRD_3.2_MIGRATION_NOTES.md`
- `FRONTEND_LOCALHOST_IMPLEMENTATION_GUIDE.md`
- `CLICKUP CRD FIELD AUDIT`
- `secrets_local_phase2_example(2).py` - superseded by `secrets_local.example.py`
- `crd_postgresql_schema.sql` - older schema; do not confuse with the V4 migration

### Sensitive or operational files

- `secrets.local` - remove from Git and the migration bundle; rotate the ClickUp
  token if this tracked file contains a real credential
- `crd_dashboard_before_v4.dump` - move to secure backup storage until rollback is
  no longer needed; do not keep it in the active source tree

## Suggested target layout

```text
MissionControl/
|-- .gitignore
|-- README.md
|-- requirements.txt
|-- secrets_local.example.py
|-- backend/
|-- etl/
|-- frontend/
|   |-- src/
|   |-- package.json
|   |-- package-lock.json
|   `-- build configuration
|-- sql/
|   `-- migrations/
|-- tests/
|-- docs/
`-- project-intelligence/
```

Do not delete or archive migration backups until the V4 database migration has
been verified and the rollback window has closed.
