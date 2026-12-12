SELECT
    occurred_at,
    pipeline_name,
    component,
    task_id,
    error_code,
    error_message
FROM audit.v_errors_recent
WHERE is_resolved = false
ORDER BY occurred_at DESC NULLS LAST
LIMIT 10;
