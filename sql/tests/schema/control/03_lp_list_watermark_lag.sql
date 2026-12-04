-- ============================================================
-- Script Name : 03_lp_list_watermark_lag.sql
-- Purpose     : List watermark freshness lag per source table.
-- Output      : pipeline_name, source_system, source_schema, source_table, layer,
--               target_table, watermark_column, watermark_data_type,
--               watermark_value, watermark_updated_at, lag_seconds, status.
-- Source      : control.v_watermark_lag.
-- Note        : ordered largest lag first.
-- ============================================================

SELECT
    pipeline_name,
    source_system,
    source_schema,
    source_table,
    layer,
    target_table,
    watermark_column,
    watermark_data_type,
    watermark_value,
    watermark_updated_at,
    lag_seconds,
    status
FROM control.v_watermark_lag
ORDER BY lag_seconds DESC NULLS LAST;
