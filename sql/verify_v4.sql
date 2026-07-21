-- Run after 004_multi_project.sql.
SELECT project_id, clickup_id, scope_type, name, status, is_active
FROM projects
ORDER BY created_at;

SELECT project_id, COUNT(*) AS issue_count
FROM issues
GROUP BY project_id
ORDER BY project_id;

SELECT project_id, COUNT(*) AS location_count
FROM issue_locations
GROUP BY project_id
ORDER BY project_id;

SELECT project_id, status, started_at, completed_at
FROM sync_runs
ORDER BY id DESC
LIMIT 10;

SELECT
    (SELECT COUNT(*) FROM issues WHERE project_id IS NULL) AS issues_without_project,
    (SELECT COUNT(*) FROM issue_locations WHERE project_id IS NULL) AS locations_without_project,
    (SELECT COUNT(*) FROM issue_snapshots WHERE project_id IS NULL) AS snapshots_without_project,
    (SELECT COUNT(*) FROM sync_runs WHERE project_id IS NULL) AS sync_runs_without_project;
