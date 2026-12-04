-- ============================================================
-- Script Name : 01_lp_list_recent_batches.sql
-- Purpose     : List recent pipeline batch runs with task, dbt,
--               data-quality and reconciliation health counts.
-- Output      : batch_id, pipeline_name, airflow_dag_id, airflow_run_id, logical_date,
--               status, attempt_number, triggered_by, started_at, finished_at,
--               duration_seconds, tasks_total, tasks_failed, dbt_nodes_total,
--               dbt_nodes_failed, dq_checks_total, dq_checks_failed,
--               dq_failing_rows, recon_mismatches, errors_open, error_message.
-- Source      : audit.v_batch_summary.
-- Note        : last 30 days; ordered most recent first.
-- ============================================================

SELECT
    batch_id,
    pipeline_name,
    airflow_dag_id,
    airflow_run_id,
    logical_date,
    status,
    attempt_number,
    triggered_by,
    started_at,
    finished_at,
    duration_seconds,
    tasks_total,
    tasks_failed,
    dbt_nodes_total,
    dbt_nodes_failed,
    dq_checks_total,
    dq_checks_failed,
    dq_failing_rows,
    recon_mismatches,
    errors_open,
    error_message
FROM audit.v_batch_summary
WHERE started_at >= NOW() - INTERVAL '30 days'
ORDER BY started_at DESC;
