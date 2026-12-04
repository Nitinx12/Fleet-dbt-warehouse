-- ============================================================
-- Script Name : 14_lp_list_stream_health.sql
-- Purpose     : List latest streaming health per stream:
--               lag, event age, window volumes, rejects.
-- Output      : health_id, stream_name, topic, source, observed_at, partition_lag,
--               newest_event_age_seconds, rows_raw, rows_window, rows_alert,
--               rejected, late_dropped, message.
-- Source      : audit.v_stream_health_latest.
-- Note        : ordered worst partition lag first; history in
--               audit.v_stream_health_history.
-- ============================================================

SELECT
    health_id,
    stream_name,
    topic,
    source,
    observed_at,
    partition_lag,
    newest_event_age_seconds,
    rows_raw,
    rows_window,
    rows_alert,
    rejected,
    late_dropped,
    message
FROM audit.v_stream_health_latest
ORDER BY partition_lag DESC NULLS LAST;
