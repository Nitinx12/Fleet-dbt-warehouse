-- ============================================================
-- Script Name : 09_lp_list_dq_check_history.sql
-- Purpose     : Per data-quality check history: runs by status,
--               failing rows, last status, last checked time.
-- Output      : check_name, check_type, layer, target_schema, target_table, column_name,
--               checks_total, checks_passed, checks_failed, checks_warned, checks_skipped,
--               total_failing_rows, last_status, last_checked_at.
-- Source      : audit.data_quality_results.
-- Note        : ordered failed first, then most recent.
-- ============================================================

SELECT
    check_name,
    check_type,
    layer,
    target_schema,
    target_table,
    column_name,
    COUNT(*) AS checks_total,
    COUNT(*) FILTER (WHERE status = 'PASS') AS checks_passed,
    COUNT(*) FILTER (WHERE status = 'FAIL') AS checks_failed,
    COUNT(*) FILTER (WHERE status = 'WARN') AS checks_warned,
    COUNT(*) FILTER (WHERE status = 'SKIPPED') AS checks_skipped,
    SUM(failing_rows) AS total_failing_rows,
    (ARRAY_AGG(status ORDER BY checked_at DESC))[1] AS last_status,
    MAX(checked_at) AS last_checked_at
FROM audit.data_quality_results
GROUP BY check_name, check_type, layer, target_schema, target_table, column_name
ORDER BY checks_failed DESC, checks_warned DESC, last_checked_at DESC;
