-- ============================================================
-- Script Name : 06_lp_list_dbt_node_history.sql
-- Purpose     : Per dbt node run history: counts by status,
--               duration stats, rows affected, last status.
-- Output      : node_unique_id, node_name, resource_type, target_schema, materialization,
--               runs, successes, errors, skipped, avg_execution_seconds,
--               max_execution_seconds, total_rows_affected, last_status, last_executed_at.
-- Source      : audit.dbt_run_results.
-- Note        : ordered errors first, then slowest average.
-- ============================================================

SELECT
    node_unique_id,
    node_name,
    resource_type,
    target_schema,
    materialization,
    COUNT(*) AS runs,
    COUNT(*) FILTER (WHERE status = 'SUCCESS') AS successes,
    COUNT(*) FILTER (WHERE status = 'ERROR') AS errors,
    COUNT(*) FILTER (WHERE status = 'SKIPPED') AS skipped,
    ROUND(AVG(execution_seconds)::NUMERIC, 3) AS avg_execution_seconds,
    ROUND(MAX(execution_seconds)::NUMERIC, 3) AS max_execution_seconds,
    SUM(rows_affected) AS total_rows_affected,
    (ARRAY_AGG(status ORDER BY executed_at DESC))[1] AS last_status,
    MAX(executed_at) AS last_executed_at
FROM audit.dbt_run_results
GROUP BY node_unique_id, node_name, resource_type, target_schema, materialization
ORDER BY errors DESC, avg_execution_seconds DESC NULLS LAST;
