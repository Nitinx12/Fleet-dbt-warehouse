-- ============================================================
-- Script Name : 02_lp_list_source_tables.sql
-- Purpose     : List source tables per pipeline with load
--               settings and current watermark.
-- Output      : source_table_id, pipeline_id, pipeline_name, source_system, source_schema,
--               source_table, target_schema, target_table, load_type, watermark_column,
--               watermark_data_type, primary_key_columns, load_order, is_active,
--               watermark_value, last_batch_id, watermark_updated_at.
-- Source      : control.source_table + control.pipeline + control.watermark.
-- Note        : ordered by pipeline, load_order.
-- ============================================================

SELECT
    s.source_table_id,
    s.pipeline_id,
    p.pipeline_name,
    s.source_system,
    s.source_schema,
    s.source_table,
    s.target_schema,
    s.target_table,
    s.load_type,
    s.watermark_column,
    s.watermark_data_type,
    s.primary_key_columns,
    s.load_order,
    s.is_active,
    w.watermark_value,
    w.last_batch_id,
    w.updated_at AS watermark_updated_at
FROM control.source_table s
JOIN control.pipeline p ON p.pipeline_id = s.pipeline_id
LEFT JOIN control.watermark w ON w.source_table_id = s.source_table_id
ORDER BY p.pipeline_name, s.load_order;
