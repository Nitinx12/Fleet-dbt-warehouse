-- 10_dashboard_views.sql
-- Additional read-only dashboard views; grants only allowlisted aggregate views.

BEGIN;

CREATE OR REPLACE VIEW control.v_watermark_lag AS
SELECT
    p.pipeline_name,
    st.source_system,
    st.source_schema,
    st.source_table,
    st.target_schema AS layer,
    st.target_table,
    st.watermark_column,
    st.watermark_data_type,
    w.watermark_value,
    w.updated_at AS watermark_updated_at,
    GREATEST(0, EXTRACT(EPOCH FROM (now() - w.updated_at)))::numeric AS lag_seconds,
    CASE
        WHEN w.updated_at IS NULL THEN 'UNKNOWN'
        WHEN EXTRACT(EPOCH FROM (now() - w.updated_at)) >= 21600 THEN 'FAIL'
        WHEN EXTRACT(EPOCH FROM (now() - w.updated_at)) >= 3600 THEN 'WARN'
        ELSE 'OK'
    END AS status
FROM control.source_table st
JOIN control.pipeline p ON p.pipeline_id = st.pipeline_id
LEFT JOIN control.watermark w ON w.source_table_id = st.source_table_id
WHERE st.is_active AND st.load_type = 'INCREMENTAL';

COMMENT ON VIEW control.v_watermark_lag IS
    'Dashboard feed: watermark lag per active incremental source table.';

CREATE OR REPLACE VIEW control.v_watermark_history_recent AS
SELECT
    h.history_id,
    p.pipeline_name,
    st.source_system,
    st.source_table,
    st.target_table,
    st.target_schema AS layer,
    h.batch_id,
    h.change_type,
    h.old_value,
    h.new_value,
    h.reason,
    h.changed_at,
    h.changed_by
FROM control.watermark_history h
JOIN control.source_table st ON st.source_table_id = h.source_table_id
JOIN control.pipeline p ON p.pipeline_id = st.pipeline_id
WHERE h.changed_at >= now() - interval '90 days';

COMMENT ON VIEW control.v_watermark_history_recent IS
    'Dashboard feed: recent watermark advances/resets for debugging and backfills.';

CREATE OR REPLACE VIEW audit.v_reconciliation_latest AS
SELECT DISTINCT ON (r.target_layer, r.target_object)
    r.recon_id,
    r.batch_id,
    p.pipeline_name,
    b.airflow_dag_id,
    b.logical_date,
    b.started_at AS batch_started_at,
    r.source_system,
    r.source_object,
    r.target_layer,
    r.target_object,
    r.source_row_count,
    r.target_row_count,
    r.row_difference,
    CASE WHEN r.source_row_count = 0 THEN NULL
         ELSE ROUND(ABS(r.row_difference)::numeric / r.source_row_count * 100, 4)
    END AS difference_pct,
    r.tolerance_pct,
    r.status,
    r.message,
    r.checked_at
FROM audit.reconciliation_results r
JOIN control.batch b ON b.batch_id = r.batch_id
JOIN control.pipeline p ON p.pipeline_id = b.pipeline_id
ORDER BY r.target_layer, r.target_object, r.checked_at DESC;

COMMENT ON VIEW audit.v_reconciliation_latest IS
    'Dashboard feed: latest reconciliation per target object.';

CREATE OR REPLACE VIEW audit.v_task_durations AS
SELECT
    t.task_log_id,
    t.batch_id,
    p.pipeline_name,
    b.airflow_dag_id,
    b.airflow_run_id,
    b.logical_date,
    b.status AS batch_status,
    t.task_id,
    t.map_index,
    t.try_number,
    t.layer,
    t.status,
    t.started_at,
    t.ended_at,
    t.duration_seconds,
    t.rows_processed,
    t.error_message
FROM audit.task_run_log t
JOIN control.batch b ON b.batch_id = t.batch_id
JOIN control.pipeline p ON p.pipeline_id = b.pipeline_id
WHERE t.started_at >= now() - interval '90 days';

COMMENT ON VIEW audit.v_task_durations IS
    'Dashboard feed: task timing for batch Gantt and slowest-task views.';

CREATE OR REPLACE VIEW audit.v_errors_recent AS
SELECT
    e.error_id,
    e.batch_id,
    p.pipeline_name,
    e.occurred_at,
    e.severity,
    e.component,
    e.layer,
    e.airflow_dag_id,
    e.task_id,
    e.error_code,
    regexp_replace(COALESCE(e.error_message, ''), '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', '[redacted-email]', 'g') AS error_message,
    e.is_resolved,
    e.resolved_at
FROM audit.error_log e
LEFT JOIN control.batch b ON b.batch_id = e.batch_id
LEFT JOIN control.pipeline p ON p.pipeline_id = b.pipeline_id
WHERE e.occurred_at >= now() - interval '90 days';

COMMENT ON VIEW audit.v_errors_recent IS
    'Dashboard feed: recent redacted errors; no row payloads or secrets.';

CREATE OR REPLACE VIEW audit.v_stream_health_latest AS
SELECT DISTINCT ON (h.stream_name)
    h.health_id,
    h.stream_name,
    h.topic,
    h.source,
    h.observed_at,
    h.partition_lag,
    h.newest_event_age_seconds,
    h.rows_raw,
    h.rows_window,
    h.rows_alert,
    h.rejected,
    h.late_dropped,
    regexp_replace(COALESCE(h.message, ''), '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', '[redacted-email]', 'g') AS message
FROM audit.stream_health h
ORDER BY h.stream_name, h.observed_at DESC;

COMMENT ON VIEW audit.v_stream_health_latest IS
    'Dashboard feed: latest stream health signal per supervised stream.';

CREATE OR REPLACE VIEW audit.v_stream_health_history AS
SELECT
    h.health_id,
    h.stream_name,
    h.topic,
    h.source,
    h.observed_at,
    h.partition_lag,
    h.newest_event_age_seconds,
    h.rows_raw,
    h.rows_window,
    h.rows_alert,
    h.rejected,
    h.late_dropped,
    regexp_replace(COALESCE(h.message, ''), '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', '[redacted-email]', 'g') AS message
FROM audit.stream_health h
WHERE h.observed_at >= now() - interval '90 days';

COMMENT ON VIEW audit.v_stream_health_history IS
    'Dashboard feed: recent stream health history for lag and throughput charts.';

CREATE OR REPLACE VIEW realtime.v_alerts_open AS
SELECT
    a.event_id,
    a.facility_id,
    a.status,
    a.opened_at,
    a.resolved_at,
    a.updated_at,
    CASE WHEN a.status = 'OPEN' THEN GREATEST(0, EXTRACT(EPOCH FROM (now() - a.opened_at)) / 60)::numeric
         ELSE NULL END AS age_minutes
FROM realtime.detention_alert a
WHERE a.updated_at >= now() - interval '90 days';

COMMENT ON VIEW realtime.v_alerts_open IS
    'Dashboard feed: recent detention alerts with age for open items.';

GRANT SELECT ON
    control.v_watermark_lag,
    control.v_watermark_history_recent,
    audit.v_reconciliation_latest,
    audit.v_task_durations,
    audit.v_errors_recent,
    audit.v_stream_health_latest,
    audit.v_stream_health_history,
    realtime.v_alerts_open
TO dashboard_ro;

COMMIT;
