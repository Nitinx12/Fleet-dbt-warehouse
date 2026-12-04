-- ============================================================
-- Script Name : 03_lp_list_failed_tasks.sql
-- Purpose     : List failed Airflow task attempts with duration,
--               rows processed and error context.
-- Output      : task_log_id, batch_id, airflow_dag_id, airflow_run_id, task_id,
--               map_index, try_number, layer, status, started_at, ended_at,
--               duration_seconds, rows_processed, error_message.
-- Source      : audit.task_run_log (status = 'FAILED').
-- Note        : ordered most recent first.
-- ============================================================

SELECT
    task_log_id,
    batch_id,
    airflow_dag_id,
    airflow_run_id,
    task_id,
    map_index,
    try_number,
    layer,
    status,
    started_at,
    ended_at,
    duration_seconds,
    rows_processed,
    error_message
FROM audit.task_run_log
WHERE status = 'FAILED'
ORDER BY ended_at DESC;
