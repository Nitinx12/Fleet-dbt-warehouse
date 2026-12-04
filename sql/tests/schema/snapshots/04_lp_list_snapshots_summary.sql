-- ============================================================
-- Script Name : 04_lp_list_snapshots_summary.sql
-- Purpose     : Summarize every dbt snapshot table in the snapshots schema:
--               rows, current/historical, keys, updates, deletes, freshness.
-- Output      : snapshot_table, total_rows, current_rows, historical_rows, total_keys,
--               keys_with_updates, keys_deleted, keys_with_multiple_current_versions,
--               last_change_at, last_dbt_updated_at.
-- Note        : snapshot tables listed: snapshots.snap_customers,
--               snapshots.snap_drivers, snapshots.snap_trucks.
-- ============================================================

WITH snapshot_tables AS (
    SELECT 'snap_customers'::TEXT AS snapshot_table, customer_id AS key, dbt_scd_id, dbt_updated_at, dbt_valid_from, dbt_valid_to
    FROM snapshots.snap_customers
    UNION ALL
    SELECT 'snap_drivers', driver_id, dbt_scd_id, dbt_updated_at, dbt_valid_from, dbt_valid_to
    FROM snapshots.snap_drivers
    UNION ALL
    SELECT 'snap_trucks', truck_id, dbt_scd_id, dbt_updated_at, dbt_valid_from, dbt_valid_to
    FROM snapshots.snap_trucks
),
per_key AS (
    SELECT
        snapshot_table,
        key,
        COUNT(*) AS version_count,
        COUNT(*) FILTER (WHERE dbt_valid_to IS NULL) AS current_version_count,
        MIN(dbt_valid_from) AS first_seen_at,
        MAX(dbt_valid_from) AS last_change_at
    FROM snapshot_tables
    GROUP BY snapshot_table, key
),
per_table AS (
    SELECT
        snapshot_table,
        SUM(version_count)::BIGINT AS total_rows,
        SUM(current_version_count)::BIGINT AS current_rows,
        SUM(version_count - current_version_count)::BIGINT AS historical_rows,
        COUNT(*) AS total_keys,
        COUNT(*) FILTER (WHERE version_count > 1) AS keys_with_updates,
        COUNT(*) FILTER (WHERE current_version_count = 0) AS keys_deleted,
        COUNT(*) FILTER (WHERE current_version_count > 1) AS keys_with_multiple_current_versions,
        MAX(last_change_at) AS last_change_at
    FROM per_key
    GROUP BY snapshot_table
)
SELECT
    p.snapshot_table,
    p.total_rows,
    p.current_rows,
    p.historical_rows,
    p.total_keys,
    p.keys_with_updates,
    p.keys_deleted,
    p.keys_with_multiple_current_versions,
    p.last_change_at,
    MAX(s.dbt_updated_at) AS last_dbt_updated_at
FROM per_table p
JOIN snapshot_tables s ON s.snapshot_table = p.snapshot_table
GROUP BY
    p.snapshot_table, p.total_rows, p.current_rows, p.historical_rows,
    p.total_keys, p.keys_with_updates, p.keys_deleted,
    p.keys_with_multiple_current_versions, p.last_change_at
ORDER BY p.snapshot_table;
