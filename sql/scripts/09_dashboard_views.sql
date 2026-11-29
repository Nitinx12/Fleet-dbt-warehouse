-- =============================================================================
-- 09_dashboard_views.sql
-- Read-only dashboard feed: role, grants and control.* views.
--
--   dashboard_ro          role the Streamlit dashboard connects as (SELECT only)
--   control.v_batch_current   latest batch per pipeline for the Control page
--
-- Least privilege: the role gets USAGE on the schemas and SELECT on exactly
-- the views below; new views stay invisible until they are granted here and
-- allowlisted in dashboard/contracts/views.yml.
-- The role password is set out of band (never in this repository).
--
-- Idempotent: safe to run repeatedly.
-- Run: psql -U postgres -d fleet_warehouse -v ON_ERROR_STOP=1 -f .\sql\scripts\09_dashboard_views.sql
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- 1. dashboard_ro
-- -----------------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dashboard_ro') THEN
        CREATE ROLE dashboard_ro LOGIN;
    END IF;
END;
$$;

DO $$
DECLARE
    db text := current_database();
BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO dashboard_ro', db);
END;
$$;

GRANT USAGE ON SCHEMA control, audit TO dashboard_ro;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'realtime') THEN
        GRANT USAGE ON SCHEMA realtime TO dashboard_ro;
    END IF;
END;
$$;

-- -----------------------------------------------------------------------------
-- 2. control.v_batch_current: one row per pipeline, newest run first
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW control.v_batch_current AS
SELECT DISTINCT ON (b.pipeline_id)
       b.batch_id,
       p.pipeline_name,
       b.airflow_dag_id,
       b.airflow_run_id,
       b.logical_date,
       b.status,
       b.attempt_number,
       b.started_at,
       b.finished_at,
       ROUND(
           EXTRACT(EPOCH FROM (COALESCE(b.finished_at, now()) - b.started_at))::numeric,
           3
       ) AS duration_seconds,
       b.error_message,
       b.updated_at
FROM control.batch b
JOIN control.pipeline p
  ON p.pipeline_id = b.pipeline_id
ORDER BY b.pipeline_id, b.started_at DESC;

COMMENT ON VIEW control.v_batch_current IS
    'Dashboard feed: latest batch per pipeline with status, timing and failure text.';

-- -----------------------------------------------------------------------------
-- 3. Explicit grants: only the allowlisted dashboard views
-- -----------------------------------------------------------------------------
GRANT SELECT ON control.v_batch_current,
                audit.v_batch_summary,
                audit.v_dbt_results,
                audit.v_data_quality_results
TO dashboard_ro;

COMMIT;

-- -----------------------------------------------------------------------------
-- Verification: exactly these tables are readable by dashboard_ro
-- -----------------------------------------------------------------------------
SELECT grantee,
       table_schema,
       table_name,
       privilege_type
FROM information_schema.role_table_grants
WHERE grantee = 'dashboard_ro'
ORDER BY table_schema, table_name;
