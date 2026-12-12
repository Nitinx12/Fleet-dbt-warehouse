SELECT
    source_table,
    target_table,
    lag_seconds,
    status
FROM control.v_watermark_lag
WHERE status IN ('WARN', 'FAIL', 'UNKNOWN')
ORDER BY lag_seconds DESC NULLS LAST
LIMIT 10;
