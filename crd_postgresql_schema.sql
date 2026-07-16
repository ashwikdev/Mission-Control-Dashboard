CREATE TABLE IF NOT EXISTS sync_runs (
    id BIGSERIAL PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('running', 'success', 'failed')),
    lists_scanned INTEGER NOT NULL DEFAULT 0,
    task_occurrences_scanned INTEGER NOT NULL DEFAULT 0,
    unique_tasks_scanned INTEGER NOT NULL DEFAULT 0,
    issues_found INTEGER NOT NULL DEFAULT 0,
    inserted_count INTEGER NOT NULL DEFAULT 0,
    updated_count INTEGER NOT NULL DEFAULT 0,
    unchanged_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS issues (
    task_id TEXT PRIMARY KEY,
    custom_id TEXT,
    title TEXT NOT NULL,
    clickup_url TEXT,
    component TEXT,
    environment TEXT CHECK (environment IN ('production', 'uat', 'unknown')),
    raw_status TEXT,
    status_category TEXT,
    status_color TEXT,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ,
    closed_at TIMESTAMPTZ,
    parent_task_id TEXT,
    is_subtask BOOLEAN NOT NULL DEFAULT FALSE,
    is_reportable BOOLEAN NOT NULL DEFAULT TRUE,
    home_list_id TEXT,
    home_list_name TEXT,
    rca_text TEXT,
    ca_text TEXT,
    pa_text TEXT,
    rca_present BOOLEAN NOT NULL DEFAULT FALSE,
    ca_present BOOLEAN NOT NULL DEFAULT FALSE,
    pa_present BOOLEAN NOT NULL DEFAULT FALSE,
    first_seen_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL,
    source_updated_at TIMESTAMPTZ,
    record_hash TEXT
);

CREATE TABLE IF NOT EXISTS issue_locations (
    task_id TEXT NOT NULL REFERENCES issues(task_id) ON DELETE CASCADE,
    list_id TEXT NOT NULL,
    list_name TEXT NOT NULL,
    folder_id TEXT,
    folder_name TEXT,
    is_home_location BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (task_id, list_id)
);

CREATE TABLE IF NOT EXISTS issue_snapshots (
    id BIGSERIAL PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES issues(task_id) ON DELETE CASCADE,
    sync_run_id BIGINT NOT NULL REFERENCES sync_runs(id) ON DELETE CASCADE,
    captured_at TIMESTAMPTZ NOT NULL,
    raw_status TEXT,
    environment TEXT,
    rca_present BOOLEAN NOT NULL,
    ca_present BOOLEAN NOT NULL,
    pa_present BOOLEAN NOT NULL,
    rca_text TEXT,
    ca_text TEXT,
    pa_text TEXT,
    record_hash TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_issues_environment_created
    ON issues(environment, created_at);
CREATE INDEX IF NOT EXISTS idx_issues_status ON issues(raw_status);
CREATE INDEX IF NOT EXISTS idx_issues_parent_task ON issues(parent_task_id);
CREATE INDEX IF NOT EXISTS idx_issues_reportable_subtask
    ON issues(is_reportable, is_subtask);
CREATE INDEX IF NOT EXISTS idx_issues_rca_present ON issues(rca_present);
CREATE INDEX IF NOT EXISTS idx_issues_ca_present ON issues(ca_present);
CREATE INDEX IF NOT EXISTS idx_issues_pa_present ON issues(pa_present);
CREATE INDEX IF NOT EXISTS idx_issue_locations_folder ON issue_locations(folder_id);
CREATE INDEX IF NOT EXISTS idx_issue_locations_list ON issue_locations(list_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_task_captured
    ON issue_snapshots(task_id, captured_at DESC);
