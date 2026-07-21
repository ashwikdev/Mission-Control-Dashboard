BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS analysis_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL,
    task_id TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    trigger_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'collecting_context', 'scoring', 'generating', 'validating', 'completed', 'failed', 'cancelled')),
    attempt_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    claimed_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_code TEXT,
    error_message TEXT,
    UNIQUE (project_id, task_id, source_hash, trigger_type)
);

CREATE TABLE IF NOT EXISTS analysis_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID NOT NULL REFERENCES analysis_jobs(id) ON DELETE CASCADE,
    project_id UUID NOT NULL,
    task_id TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    model_provider TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT,
    prompt_version TEXT NOT NULL,
    rubric_version TEXT NOT NULL,
    context_json JSONB NOT NULL,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    failed_at TIMESTAMPTZ,
    input_token_count INTEGER,
    output_token_count INTEGER,
    error_code TEXT,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS field_assessments (
    id BIGSERIAL PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    field_type TEXT NOT NULL CHECK (field_type IN ('rca', 'ca', 'pa')),
    source_text TEXT,
    applicable BOOLEAN NOT NULL DEFAULT TRUE,
    deterministic_score INTEGER CHECK (deterministic_score BETWEEN 0 AND 100),
    ai_score INTEGER CHECK (ai_score BETWEEN 0 AND 100),
    confidence NUMERIC(5,4),
    rating TEXT,
    summary TEXT,
    strengths JSONB NOT NULL DEFAULT '[]'::jsonb,
    weaknesses JSONB NOT NULL DEFAULT '[]'::jsonb,
    missing_information JSONB NOT NULL DEFAULT '[]'::jsonb,
    suggested_text TEXT,
    technical_validation_status TEXT NOT NULL DEFAULT 'not_performed',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (run_id, field_type)
);

CREATE TABLE IF NOT EXISTS analysis_insights (
    run_id UUID PRIMARY KEY REFERENCES analysis_runs(id) ON DELETE CASCADE,
    overall_score INTEGER CHECK (overall_score BETWEEN 0 AND 100),
    overall_confidence NUMERIC(5,4),
    task_summary TEXT,
    recommended_tests JSONB NOT NULL DEFAULT '[]'::jsonb,
    cross_field_findings JSONB NOT NULL DEFAULT '[]'::jsonb,
    important_limitation TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_analysis_jobs_queue ON analysis_jobs(status, created_at);
CREATE INDEX IF NOT EXISTS idx_analysis_runs_issue ON analysis_runs(project_id, task_id, completed_at DESC);

CREATE OR REPLACE VIEW latest_issue_analysis AS
WITH ranked AS (
    SELECT runs.*,
           ROW_NUMBER() OVER (
               PARTITION BY runs.project_id, runs.task_id
               ORDER BY runs.completed_at DESC NULLS LAST, runs.id DESC
           ) AS position
    FROM analysis_runs AS runs
    WHERE runs.status = 'completed'
)
SELECT
    ranked.project_id,
    ranked.task_id,
    ranked.source_hash,
    ranked.id AS run_id,
    insights.overall_score,
    insights.overall_confidence,
    insights.task_summary,
    insights.recommended_tests,
    insights.cross_field_findings,
    insights.important_limitation,
    rca.ai_score AS rca_score,
    ca.ai_score AS ca_score,
    pa.ai_score AS pa_score,
    ranked.completed_at
FROM ranked
JOIN analysis_insights AS insights ON insights.run_id = ranked.id
LEFT JOIN field_assessments AS rca ON rca.run_id = ranked.id AND rca.field_type = 'rca'
LEFT JOIN field_assessments AS ca ON ca.run_id = ranked.id AND ca.field_type = 'ca'
LEFT JOIN field_assessments AS pa ON pa.run_id = ranked.id AND pa.field_type = 'pa'
WHERE ranked.position = 1;

COMMIT;
