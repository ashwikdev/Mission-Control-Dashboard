# Mission Control agent instructions

Before modifying application code:

1. Read `PROJECT_TREE.md`.
2. Run `./terag query "<user task>" --budget 2500`.
3. Load only the returned excerpts, their direct dependencies, and relevant tests.
4. Preserve the API and data invariants in `docs/refactoring/`.
5. Run targeted tests, then the documented full verification gate.
6. Run `./terag build` after moving files, routes, symbols, or database objects.

Never load `.venv`, `frontend/node_modules`, snapshots, logs, dumps, secrets, or
the full generated graph into model context unless the task explicitly requires it.
