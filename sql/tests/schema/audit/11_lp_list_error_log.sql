-- ============================================================
-- Script Name : 11_lp_list_error_log.sql
-- Purpose     : List pipeline errors with severity, component,
--               layer, task context and resolution state.
-- Output      : error_id, batch_id, occurred_at, severity, component, layer,
--               airflow_dag_id, task_id, error_code, error_message, error_detail,
--               is_resolved, resolved_at, resolved_by, resolution_note.
-- Source      : audit.error_log.
-- Note        : unresolved first, then most recent; see
--               12_lp_list_unresolved_errors.sql for unresolved only.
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
    error_detail,
    is_resolved,
    resolved_at,
    resolved_by,
    resolution_note
FROM audit.error_log
ORDER BY is_resolved, occurred_at DESC;
