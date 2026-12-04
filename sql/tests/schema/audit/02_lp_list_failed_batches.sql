-- ============================================================
-- Script Name : 02_lp_list_failed_batches.sql
-- Purpose     : List failed pipeline batch runs with task, dbt,
--               data-quality and reconciliation failure counts.
-- Output      : batch_id, pipeline_name, airflow_dag_id, airflow_run_id, logical_date,
--               status, attempt_number, started_at, finished_at, duration_seconds,
--               tasks_total, tasks_failed, dbt_nodes_failed, dq_checks_failed,
--               recon_mismatches, errors_open, error_message.
-- Source      : audit.v_batch_summary (control.batch.status = 'FAILED').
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
    tasks_total,
    tasks_failed,
    dbt_nodes_failed,
    dq_checks_failed,
    recon_mismatches,
    errors_open,
    error_message
FROM audit.v_batch_summary
WHERE status = 'FAILED'
ORDER BY started_at DESC;
