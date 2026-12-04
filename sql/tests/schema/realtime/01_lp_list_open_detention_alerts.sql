-- ============================================================
-- Script Name : 01_lp_list_open_detention_alerts.sql
-- Purpose     : List open detention alerts with facility context
--               and time open.
-- Output      : event_id, facility_id, facility_name, facility_type, city, state,
--               status, opened_at, resolved_at, updated_at, open_age_seconds.
-- Source      : realtime.detention_alert + silver.facilities.
-- Note        : status = 'OPEN', ordered longest open first.
-- ============================================================

SELECT
    a.event_id,
    a.facility_id,
    f.facility_name,
    f.facility_type,
    f.city,
    f.state,
    a.status,
    a.opened_at,
    a.resolved_at,
    a.updated_at,
    ROUND(EXTRACT(EPOCH FROM (NOW() - a.opened_at))::NUMERIC, 3) AS open_age_seconds
FROM realtime.detention_alert a
LEFT JOIN silver.facilities f ON f.facility_id = a.facility_id
WHERE a.status = 'OPEN'
ORDER BY a.opened_at ASC;
