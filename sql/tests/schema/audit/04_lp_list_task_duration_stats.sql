-- ============================================================
-- Script Name : 04_lp_list_task_duration_stats.sql
-- Purpose     : Per-task duration and reliability statistics
--               across all recorded runs.
-- Output      : pipeline_name, airflow_dag_id, task_id, layer, runs, failed_runs,
--               avg_duration_seconds, min_duration_seconds, max_duration_seconds,
--               p95_duration_seconds, total_rows_processed, last_ended_at.
-- Source      : audit.v_task_durations.
-- Note        : ordered slowest average first.
-- ============================================================

SELECT
    pipeline_name,
    airflow_dag_id,
    task_id,
    layer,
    COUNT(*) AS runs,
    COUNT(*) FILTER (WHERE status = 'FAILED') AS failed_runs,
    ROUND(AVG(duration_seconds)::NUMERIC, 3) AS avg_duration_seconds,
    ROUND(MIN(duration_seconds)::NUMERIC, 3) AS min_duration_seconds,
    ROUND(MAX(duration_seconds)::NUMERIC, 3) AS max_duration_seconds,
    ROUND((PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY duration_seconds))::NUMERIC, 3) AS p95_duration_seconds,
    SUM(rows_processed) AS total_rows_processed,
    MAX(ended_at) AS last_ended_at
FROM audit.v_task_durations
GROUP BY pipeline_name, airflow_dag_id, task_id, layer
ORDER BY avg_duration_seconds DESC NULLS LAST;
