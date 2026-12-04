-- ============================================================
-- Script Name : 01_lp_list_pipelines.sql
-- Purpose     : List registered pipelines with schedule, owner
--               and source-table counts.
-- Output      : pipeline_id, pipeline_name, airflow_dag_id, description, schedule_cron,
--               owner, is_active, source_tables, active_source_tables,
--               created_at, updated_at.
-- Source      : control.pipeline + control.source_table.
-- Note        : ordered by pipeline_name.
-- ============================================================

SELECT
    p.pipeline_id,
    p.pipeline_name,
    p.airflow_dag_id,
    p.description,
    p.schedule_cron,
    p.owner,
    p.is_active,
    COUNT(s.source_table_id) AS source_tables,
    COUNT(s.source_table_id) FILTER (WHERE s.is_active) AS active_source_tables,
    p.created_at,
    p.updated_at
FROM control.pipeline p
LEFT JOIN control.source_table s ON s.pipeline_id = p.pipeline_id
GROUP BY
    p.pipeline_id, p.pipeline_name, p.airflow_dag_id, p.description,
    p.schedule_cron, p.owner, p.is_active, p.created_at, p.updated_at
ORDER BY p.pipeline_name;
