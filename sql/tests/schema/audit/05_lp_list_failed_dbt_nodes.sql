-- ============================================================
-- Script Name : 05_lp_list_failed_dbt_nodes.sql
-- Purpose     : List failed dbt nodes (models, snapshots, tests)
--               with invocation context and error message.
-- Output      : batch_id, dbt_invocation_id, dbt_command, node_unique_id, node_name,
--               resource_type, target_schema, materialization, status,
--               execution_seconds, message, executed_at.
-- Source      : audit.dbt_run_results (status = 'ERROR').
-- Note        : ordered most recent first.
-- ============================================================

SELECT
    batch_id,
    dbt_invocation_id,
    dbt_command,
    node_unique_id,
    node_name,
    resource_type,
    target_schema,
    materialization,
    status,
    execution_seconds,
    message,
    executed_at
FROM audit.dbt_run_results
WHERE status = 'ERROR'
ORDER BY executed_at DESC;
