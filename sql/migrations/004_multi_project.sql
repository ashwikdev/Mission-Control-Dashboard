-- CRD Control Center Version 4 multi-project migration.
--
-- Applies to the existing Version 3.2 schema and preserves the current NVT data.
-- Run once as the crd_app database user.
--
-- Legacy NVT project UUID is deterministic so API, ETL, and migration agree.
--     00000000-0000-4000-8000-000000000001

BEGIN;

CREATE TABLE IF NOT EXISTS projects (
    project_id UUID PRIMARY KEY,
    clickup_id TEXT NOT NULL,
    scope_type TEXT NOT NULL CHECK (scope_type IN ('space', 'folder', 'list')),
    name TEXT NOT NULL,
    workspace_id TEXT,
    workspace_name TEXT,
    space_id TEXT,
    space_name TEXT,
    folder_id TEXT,
    folder_name TEXT,
    list_id TEXT,
    list_name TEXT,
    status TEXT NOT NULL DEFAULT 'validating'
        CHECK (status IN (
            'validating', 'initial_sync', 'syncing', 'ready',
            'warning', 'failed', 'inactive'
        )),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    last_successful_sync_at TIMESTAMPTZ,
    last_sync_status TEXT,
    last_sync_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (clickup_id, scope_type)
);

CREATE TABLE IF NOT EXISTS project_lists (
    project_id UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    list_id TEXT NOT NULL,
    list_name TEXT NOT NULL,
    folder_id TEXT,
    folder_name TEXT,
    space_id TEXT,
    is_supported BOOLEAN NOT NULL DEFAULT FALSE,
    mapping_warning TEXT,
    last_verified_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (project_id, list_id)
);

CREATE TABLE IF NOT EXISTS project_field_mappings (
    id BIGSERIAL PRIMARY KEY,
    project_id UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    list_id TEXT NOT NULL,
    logical_field_name TEXT NOT NULL
        CHECK (logical_field_name IN ('issue_type', 'rca', 'ca', 'pa')),
    clickup_field_id TEXT,
    clickup_field_name TEXT,
    field_type TEXT,
    production_option_id TEXT,
    production_option_name TEXT,
    uat_option_id TEXT,
    uat_option_name TEXT,
    mapping_status TEXT NOT NULL
        CHECK (mapping_status IN ('resolved', 'missing', 'ambiguous')),
    last_verified_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (project_id, list_id, logical_field_name),
    FOREIGN KEY (project_id, list_id)
        REFERENCES project_lists(project_id, list_id)
        ON DELETE CASCADE
);

-- Insert the current single-space NVT project before adding required foreign keys.
INSERT INTO projects (
    project_id,
    clickup_id,
    scope_type,
    name,
    workspace_id,
    space_id,
    space_name,
    status,
    is_active,
    last_successful_sync_at,
    last_sync_status
)
VALUES (
    '00000000-0000-4000-8000-000000000001'::uuid,
    '90161216234',
    'space',
    'NVT Groups',
    '43231889',
    '90161216234',
    'NVT Groups',
    'ready',
    TRUE,
    (SELECT MAX(completed_at) FROM sync_runs WHERE status = 'success'),
    CASE
        WHEN EXISTS (SELECT 1 FROM sync_runs WHERE status = 'success')
        THEN 'success'
        ELSE NULL
    END
)
ON CONFLICT (clickup_id, scope_type) DO NOTHING;

ALTER TABLE issues ADD COLUMN IF NOT EXISTS project_id UUID;
ALTER TABLE issue_locations ADD COLUMN IF NOT EXISTS project_id UUID;
ALTER TABLE issue_snapshots ADD COLUMN IF NOT EXISTS project_id UUID;
ALTER TABLE sync_runs ADD COLUMN IF NOT EXISTS project_id UUID;

UPDATE issues
SET project_id = '00000000-0000-4000-8000-000000000001'::uuid
WHERE project_id IS NULL;

UPDATE issue_locations
SET project_id = '00000000-0000-4000-8000-000000000001'::uuid
WHERE project_id IS NULL;

UPDATE issue_snapshots
SET project_id = '00000000-0000-4000-8000-000000000001'::uuid
WHERE project_id IS NULL;

UPDATE sync_runs
SET project_id = '00000000-0000-4000-8000-000000000001'::uuid
WHERE project_id IS NULL;

ALTER TABLE issues ALTER COLUMN project_id SET NOT NULL;
ALTER TABLE issue_locations ALTER COLUMN project_id SET NOT NULL;
ALTER TABLE issue_snapshots ALTER COLUMN project_id SET NOT NULL;
ALTER TABLE sync_runs ALTER COLUMN project_id SET NOT NULL;

-- Additional Version 4 synchronization diagnostics.
ALTER TABLE sync_runs ADD COLUMN IF NOT EXISTS stored_subtasks INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sync_runs ADD COLUMN IF NOT EXISTS expected_lists INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sync_runs ADD COLUMN IF NOT EXISTS failed_lists INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sync_runs ADD COLUMN IF NOT EXISTS partial_sync BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE sync_runs ADD COLUMN IF NOT EXISTS error_code TEXT;
ALTER TABLE sync_runs ADD COLUMN IF NOT EXISTS scope_type TEXT;
ALTER TABLE sync_runs ADD COLUMN IF NOT EXISTS scope_clickup_id TEXT;

-- Expand the old status check to support safe partial runs.
ALTER TABLE sync_runs DROP CONSTRAINT IF EXISTS sync_runs_status_check;
ALTER TABLE sync_runs
    ADD CONSTRAINT sync_runs_status_check
    CHECK (status IN ('running', 'success', 'partial', 'failed'));

-- Replace old single-project relationships and keys.
ALTER TABLE issue_locations DROP CONSTRAINT IF EXISTS issue_locations_task_id_fkey;
ALTER TABLE issue_snapshots DROP CONSTRAINT IF EXISTS issue_snapshots_task_id_fkey;
ALTER TABLE issue_snapshots DROP CONSTRAINT IF EXISTS issue_snapshots_sync_run_id_fkey;

ALTER TABLE issue_locations DROP CONSTRAINT IF EXISTS issue_locations_pkey;
ALTER TABLE issues DROP CONSTRAINT IF EXISTS issues_pkey;

ALTER TABLE issues
    ADD CONSTRAINT issues_pkey PRIMARY KEY (project_id, task_id);

ALTER TABLE issue_locations
    ADD CONSTRAINT issue_locations_pkey PRIMARY KEY (project_id, task_id, list_id);

ALTER TABLE issues
    ADD CONSTRAINT issues_project_id_fkey
    FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE;

ALTER TABLE issue_locations
    ADD CONSTRAINT issue_locations_issue_fkey
    FOREIGN KEY (project_id, task_id)
    REFERENCES issues(project_id, task_id)
    ON DELETE CASCADE;

ALTER TABLE sync_runs
    ADD CONSTRAINT sync_runs_project_id_fkey
    FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE;

ALTER TABLE sync_runs
    ADD CONSTRAINT sync_runs_project_id_id_key UNIQUE (project_id, id);

ALTER TABLE issue_snapshots
    ADD CONSTRAINT issue_snapshots_issue_fkey
    FOREIGN KEY (project_id, task_id)
    REFERENCES issues(project_id, task_id)
    ON DELETE CASCADE;

ALTER TABLE issue_snapshots
    ADD CONSTRAINT issue_snapshots_sync_run_fkey
    FOREIGN KEY (project_id, sync_run_id)
    REFERENCES sync_runs(project_id, id)
    ON DELETE CASCADE;

-- Seed known List metadata from the current NVT issue locations.
INSERT INTO project_lists (
    project_id,
    list_id,
    list_name,
    folder_id,
    folder_name,
    space_id,
    is_supported,
    last_verified_at
)
SELECT DISTINCT
    '00000000-0000-4000-8000-000000000001'::uuid,
    il.list_id,
    il.list_name,
    il.folder_id,
    il.folder_name,
    '90161216234',
    TRUE,
    NOW()
FROM issue_locations AS il
WHERE il.project_id = '00000000-0000-4000-8000-000000000001'::uuid
ON CONFLICT (project_id, list_id) DO UPDATE SET
    list_name = EXCLUDED.list_name,
    folder_id = EXCLUDED.folder_id,
    folder_name = EXCLUDED.folder_name,
    space_id = EXCLUDED.space_id,
    last_verified_at = NOW();

-- Seed the known NVT field mappings. The next sync re-audits every List.
INSERT INTO project_field_mappings (
    project_id,
    list_id,
    logical_field_name,
    clickup_field_id,
    clickup_field_name,
    field_type,
    production_option_id,
    production_option_name,
    uat_option_id,
    uat_option_name,
    mapping_status
)
SELECT
    pl.project_id,
    pl.list_id,
    mapping.logical_name,
    mapping.field_id,
    mapping.field_name,
    mapping.field_type,
    mapping.prod_id,
    mapping.prod_name,
    mapping.uat_id,
    mapping.uat_name,
    'resolved'
FROM project_lists AS pl
CROSS JOIN (
    VALUES
        (
            'issue_type',
            '76fbcbde-d674-45ec-9ac8-b97909995ea9',
            'Issue Type - Web',
            'drop_down',
            '824ebadf-4232-4dc7-b85f-87557b75e126',
            'External Bug - Prod',
            '69dca4b8-1b42-4573-9b0b-1b4a203bc073',
            'External Bug - UAT'
        ),
        (
            'rca',
            'ae3c7beb-b9db-4236-a8eb-2334562eb89c',
            'RCA',
            'text',
            NULL,
            NULL,
            NULL,
            NULL
        ),
        (
            'ca',
            '41fbd0c8-6efa-41c1-acde-c3dd3cdb1498',
            'CA',
            'text',
            NULL,
            NULL,
            NULL,
            NULL
        ),
        (
            'pa',
            '2629e4a5-26b4-422b-84e4-40aaf111edaf',
            'PA',
            'text',
            NULL,
            NULL,
            NULL,
            NULL
        )
) AS mapping(
    logical_name,
    field_id,
    field_name,
    field_type,
    prod_id,
    prod_name,
    uat_id,
    uat_name
)
WHERE pl.project_id = '00000000-0000-4000-8000-000000000001'::uuid
ON CONFLICT (project_id, list_id, logical_field_name) DO NOTHING;

CREATE INDEX IF NOT EXISTS idx_projects_active
    ON projects(is_active, name);
CREATE INDEX IF NOT EXISTS idx_project_lists_project
    ON project_lists(project_id, is_supported);
CREATE INDEX IF NOT EXISTS idx_field_mappings_project_list
    ON project_field_mappings(project_id, list_id, logical_field_name);
CREATE INDEX IF NOT EXISTS idx_issues_project_environment_created
    ON issues(project_id, environment, created_at);
CREATE INDEX IF NOT EXISTS idx_issues_project_status
    ON issues(project_id, raw_status);
CREATE INDEX IF NOT EXISTS idx_issues_project_reportable_subtask
    ON issues(project_id, is_reportable, is_subtask);
CREATE INDEX IF NOT EXISTS idx_issue_locations_project_folder
    ON issue_locations(project_id, folder_id);
CREATE INDEX IF NOT EXISTS idx_issue_locations_project_list
    ON issue_locations(project_id, list_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_project_task_captured
    ON issue_snapshots(project_id, task_id, captured_at DESC);
CREATE INDEX IF NOT EXISTS idx_sync_runs_project_started
    ON sync_runs(project_id, started_at DESC);

COMMIT;
