-- ============================================================
-- Script Name : 12_lp_list_unresolved_errors.sql
-- Purpose     : List unresolved pipeline errors still needing
--               attention, ordered most recent first.
-- Output      : error_id, batch_id, occurred_at, severity, component, layer,
--               airflow_dag_id, task_id, error_code, error_message, error_detail.
-- Source      : audit.error_log (is_resolved = FALSE).
-- Note        : ordered most recent first.
-- ============================================================

SELECT
    error_id,
    batch_id,
    occurred_at,
    severity,
    component,
    layer,
    airflow_dag_id,
    task_id,
    error_code,
    error_message,
    error_detail
FROM audit.error_log
WHERE is_resolved = FALSE
ORDER BY occurred_at DESC;
