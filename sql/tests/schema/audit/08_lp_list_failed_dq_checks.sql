-- ============================================================
-- Script Name : 08_lp_list_failed_dq_checks.sql
-- Purpose     : List failed or warned data-quality checks
--               with failing row counts and context.
-- Output      : dq_result_id, batch_id, dbt_invocation_id, check_name, check_type, layer,
--               target_schema, target_table, column_name, severity, status,
--               failing_rows, message, checked_at.
-- Source      : audit.data_quality_results (status IN ('FAIL','WARN')).
-- Note        : ordered most recent first.
-- ============================================================

SELECT
    dq_result_id,
    batch_id,
    dbt_invocation_id,
    check_name,
    check_type,
    layer,
    target_schema,
    target_table,
    column_name,
    severity,
    status,
    failing_rows,
    message,
    checked_at
FROM audit.data_quality_results
WHERE status IN ('FAIL', 'WARN')
ORDER BY checked_at DESC;
