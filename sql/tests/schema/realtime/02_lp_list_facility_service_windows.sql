-- ============================================================
-- Script Name : 02_lp_list_facility_service_windows.sql
-- Purpose     : List recent per-facility service windows with
--               on-time rate and detention totals.
-- Output      : facility_id, facility_name, window_start, window_end, events_count,
--               completed_events, on_time_events, late_events, on_time_known_events,
--               on_time_pct, detention_events, detention_minutes, dwell_minutes, updated_at.
-- Source      : realtime.facility_service_window + silver.facilities.
-- Note        : last 24 hours; ordered most recent first.
-- ============================================================

SELECT
    w.facility_id,
    f.facility_name,
    w.window_start,
    w.window_end,
    w.events_count,
    w.completed_events,
    w.on_time_events,
    w.late_events,
    w.on_time_known_events,
    ROUND(100.0 * w.on_time_events / NULLIF(w.on_time_known_events, 0), 2) AS on_time_pct,
    w.detention_events,
    w.detention_minutes,
    w.dwell_minutes,
    w.updated_at
FROM realtime.facility_service_window w
LEFT JOIN silver.facilities f ON f.facility_id = w.facility_id
WHERE w.window_start >= NOW() - INTERVAL '24 hours'
ORDER BY w.window_start DESC, w.facility_id;
