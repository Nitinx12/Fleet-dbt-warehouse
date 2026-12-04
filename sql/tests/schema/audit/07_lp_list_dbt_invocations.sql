-- ============================================================
-- Script Name : 07_lp_list_dbt_invocations.sql
-- Purpose     : List dbt invocations with duration, exit code
--               and per-invocation node counts.
-- Output      : invocation_id, batch_id, dbt_command, dbt_target, started_at, finished_at,
--               duration_seconds, exit_code, nodes_total, nodes_success,
--               nodes_failed, nodes_skipped.
-- Source      : audit.dbt_invocation + audit.dbt_run_results.
-- Note        : ordered most recent first.
-- ============================================================

SELECT
    i.invocation_id,
    i.batch_id,
    i.dbt_command,
    i.dbt_target,
    i.started_at,
    i.finished_at,
    ROUND(EXTRACT(EPOCH FROM (i.finished_at - i.started_at))::NUMERIC, 3) AS duration_seconds,
    i.exit_code,
    COUNT(r.result_id) AS nodes_total,
    COUNT(r.result_id) FILTER (WHERE r.status = 'SUCCESS') AS nodes_success,
    COUNT(r.result_id) FILTER (WHERE r.status = 'ERROR') AS nodes_failed,
    COUNT(r.result_id) FILTER (WHERE r.status = 'SKIPPED') AS nodes_skipped
FROM audit.dbt_invocation i
LEFT JOIN audit.dbt_run_results r ON r.dbt_invocation_id = i.invocation_id
GROUP BY
    i.invocation_id, i.batch_id, i.dbt_command, i.dbt_target,
    i.started_at, i.finished_at, i.exit_code
ORDER BY i.started_at DESC;
