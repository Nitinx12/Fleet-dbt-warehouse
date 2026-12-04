-- ============================================================
-- Script Name : 13_lp_list_pipeline_events.sql
-- Purpose     : List pipeline lifecycle events
--               (STARTED, SUCCEEDED, FAILED, RETRIED).
-- Output      : log_id, batch_id, pipeline_name, airflow_dag_id, airflow_run_id,
--               event_type, event_message, event_at, recorded_by.
-- Source      : audit.pipeline_run_log.
-- Note        : ordered most recent first.
-- ============================================================

SELECT
    log_id,
    batch_id,
    pipeline_name,
    airflow_dag_id,
    airflow_run_id,
    event_type,
    event_message,
    event_at,
    recorded_by
FROM audit.pipeline_run_log
ORDER BY event_at DESC;
