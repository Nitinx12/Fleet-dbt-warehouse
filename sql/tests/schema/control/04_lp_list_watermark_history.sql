-- ============================================================
-- Script Name : 04_lp_list_watermark_history.sql
-- Purpose     : List recent watermark changes per source table.
-- Output      : history_id, pipeline_name, source_system, source_table, target_table,
--               layer, batch_id, change_type, old_value, new_value, reason,
--               changed_at, changed_by.
-- Source      : control.v_watermark_history_recent.
-- Note        : ordered most recent first.
-- ============================================================

SELECT
    history_id,
    pipeline_name,
    source_system,
    source_table,
    target_table,
    layer,
    batch_id,
    change_type,
    old_value,
    new_value,
    reason,
    changed_at,
    changed_by
FROM control.v_watermark_history_recent
ORDER BY changed_at DESC;
