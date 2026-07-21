# AI analysis pipeline

Mission Control scores defect-documentation quality asynchronously. ClickUp is
read only by ETL; the agent receives normalized source-database context and AI
results are stored in a separate PostgreSQL database.

## Database setup

Apply the source migration to `crd_dashboard`:

```bash
psql -h localhost -U crd_app -d crd_dashboard -v ON_ERROR_STOP=1 \
  -f sql/migrations/005_source_ai_outbox.sql
```

Create/configure `crd_ai`, then apply and verify its schema:

```bash
psql -h localhost -U crd_ai_app -d crd_ai -v ON_ERROR_STOP=1 \
  -f sql/ai/001_ai_schema.sql
psql -h localhost -U crd_ai_app -d crd_ai -f sql/ai/verify_ai_schema.sql
```

Copy the AI database and Codex settings from `secrets_local.example.py` into the
local ignored `secrets_local.py`; never copy the prototype `.env`.

## Processing

Analysis is manual-only from the issue drawer. Run the worker to process manual requests:

```bash
.venv/bin/python -m backend.workers.ai_analysis_worker
```

The command safely processes at most one item, making it suitable for a loop,
systemd timer, or scheduler. `start-dev.sh` runs the worker loop automatically
when AI is enabled. ETL changes do not enqueue analysis. The worker uses Codex
in `read-only` sandbox mode.

The issue list receives only status/score summaries in one batch query. The
drawer loads the full RCA, CA and PA analysis from its dedicated endpoint and
polls only while a run is active.
