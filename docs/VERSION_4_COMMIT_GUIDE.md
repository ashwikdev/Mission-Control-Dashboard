# Version 4 — Repository Commit and Migration Guide

## 1. Create a feature branch

From the repository root:

```bash
git switch -c feature/crd-v4-multi-project
```

Do not develop Version 4 directly on `main`.

## 2. Back up PostgreSQL before migration

```bash
pg_dump \
  -h localhost \
  -U crd_app \
  -d crd_dashboard \
  -Fc \
  > crd_dashboard_before_v4.dump
```

Keep this dump outside Git.

## 3. Copy the Version 4 files

The resulting repository should contain:

```text
backend/
etl/
sql/migrations/004_multi_project.sql
sql/verify_v4.sql
tests/
docs/
requirements.txt
secrets_local.example.py
```

Keep the real `secrets_local.py`. Do not replace it with the example and do not commit it.

Add the `.gitignore.additions` entries to your existing `.gitignore`.

## 4. Install dependencies

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## 5. Validate Python before touching the database

```bash
python -m compileall backend etl tests
pytest -q
```

## 6. Apply the migration

```bash
psql \
  -h localhost \
  -U crd_app \
  -d crd_dashboard \
  -v ON_ERROR_STOP=1 \
  -f sql/migrations/004_multi_project.sql
```

The migration attaches the existing NVT rows to:

```text
00000000-0000-4000-8000-000000000001
```

Then verify:

```bash
psql \
  -h localhost \
  -U crd_app \
  -d crd_dashboard \
  -f sql/verify_v4.sql
```

All four `*_without_project` counts must be `0`.

## 7. Start and smoke-test the API

Run from the repository root:

```bash
uvicorn backend.main:app --reload
```

Check:

```text
http://127.0.0.1:8000/api/health
http://127.0.0.1:8000/api/meta
http://127.0.0.1:8000/api/projects
http://127.0.0.1:8000/api/projects/metrics
http://127.0.0.1:8000/docs
```

Test the migrated NVT metrics:

```text
http://127.0.0.1:8000/api/metrics?project_id=00000000-0000-4000-8000-000000000001
```

## 8. Review files before staging

```bash
git status --short
git diff --stat
git diff
```

Confirm that none of these appear:

```text
secrets_local.py
*.log
snapshots/
clickup_web_issues_report*.json
crd_dashboard_before_v4.dump
.venv/
```

## 9. Recommended logical commits

### Commit 1 — Database migration

```bash
git add sql/migrations/004_multi_project.sql sql/verify_v4.sql sql/rollback_notes.md
git commit -m "feat(db): add multi-project CRD schema"
```

### Commit 2 — Backend and ETL

```bash
git add backend etl requirements.txt secrets_local.example.py tests
git commit -m "feat(api): add project-aware CRD backend and sync"
```

### Commit 3 — Documentation

```bash
git add docs .gitignore
git commit -m "docs: add CRD v4 frontend and rollout guides"
```

Using multiple commits makes review and rollback easier than one very large commit.

## 10. Push and open a pull request

```bash
git push -u origin feature/crd-v4-multi-project
```

Suggested pull-request title:

```text
CRD Version 4: multi-project onboarding, reporting, and sync
```

Suggested PR checklist:

```text
- [ ] Database backup created
- [ ] Migration applied successfully
- [ ] Existing NVT issue counts preserved
- [ ] /api/projects returns migrated NVT project
- [ ] Project metrics match issue-list counts
- [ ] New project onboarding tested with a Space/Folder/List ID
- [ ] Project refresh tested
- [ ] Project deletion confirmed to affect PostgreSQL only
- [ ] secrets_local.py is not committed
- [ ] Frontend integration document reviewed
```

## 11. Deployment order

Use this order on the company server:

1. Back up PostgreSQL.
2. Deploy code while the old backend is stopped.
3. Install requirements.
4. Apply `004_multi_project.sql`.
5. Run `verify_v4.sql`.
6. Start the Version 4 backend.
7. Smoke-test health, projects, metrics, and issues.
8. Deploy the Version 4 frontend.

Do not deploy the new frontend before the database migration and backend are live.
