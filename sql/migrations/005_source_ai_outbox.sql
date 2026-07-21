BEGIN;

ALTER TABLE issues ADD COLUMN IF NOT EXISTS description TEXT;
ALTER TABLE issues ADD COLUMN IF NOT EXISTS markdown_description TEXT;
ALTER TABLE issues ADD COLUMN IF NOT EXISTS priority TEXT;
ALTER TABLE issues ADD COLUMN IF NOT EXISTS assignees JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE issues ADD COLUMN IF NOT EXISTS tags JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE issues ADD COLUMN IF NOT EXISTS raw_task_json JSONB;
ALTER TABLE issues ADD COLUMN IF NOT EXISTS ai_source_hash TEXT;

CREATE TABLE IF NOT EXISTS analysis_outbox (
    id BIGSERIAL PRIMARY KEY,
    project_id UUID NOT NULL,
    task_id TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'issue_ready_for_analysis',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'claimed', 'completed', 'failed')),
    attempt_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    claimed_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    CONSTRAINT analysis_outbox_issue_fkey
        FOREIGN KEY (project_id, task_id)
        REFERENCES issues(project_id, task_id)
        ON DELETE CASCADE,
    CONSTRAINT analysis_outbox_event_unique
        UNIQUE (project_id, task_id, source_hash, event_type)
);

CREATE INDEX IF NOT EXISTS idx_analysis_outbox_pending
    ON analysis_outbox(status, created_at)
    WHERE status IN ('pending', 'failed');

COMMIT;
