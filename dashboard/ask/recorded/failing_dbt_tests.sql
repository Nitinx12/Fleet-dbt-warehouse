SELECT
    checked_at,
    check_name,
    target_schema,
    target_table,
    column_name,
    failing_rows,
    message
FROM audit.v_data_quality_results
WHERE check_type = 'DBT_TEST'
  AND status <> 'PASS'
ORDER BY checked_at DESC NULLS LAST
LIMIT 10;
