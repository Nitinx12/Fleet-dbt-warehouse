-- ============================================================
-- Script Name : 05_lp_list_batch_current.sql
-- Purpose     : List current pipeline batch state per batch
--               with duration and failure message.
-- Output      : batch_id, pipeline_name, airflow_dag_id, airflow_run_id, logical_date,
--               status, attempt_number, started_at, finished_at,
--               duration_seconds, error_message, updated_at.
-- Source      : control.v_batch_current.
-- Note        : ordered most recent first.
-- ============================================================

SELECT
    batch_id,
    pipeline_name,
    airflow_dag_id,
    airflow_run_id,
    logical_date,
    status,
    attempt_number,
    started_at,
    finished_at,
    duration_seconds,
    error_message,
    updated_at
FROM control.v_batch_current
ORDER BY started_at DESC;
