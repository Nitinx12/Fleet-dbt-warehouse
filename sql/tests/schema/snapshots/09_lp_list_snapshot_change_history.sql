-- ============================================================
-- Script Name : 09_lp_list_snapshot_change_history.sql
-- Purpose     : Per-key version history across every table in the snapshots schema.
-- Output      : snapshot_table, key, version_count, historical_version_count,
--               first_seen_at, last_change_at, last_closed_at,
--               has_current_version, current_dbt_scd_id.
-- Note        : ordered most-changed keys first; snapshot tables listed:
--               snapshots.snap_customers, snapshots.snap_drivers, snapshots.snap_trucks.
-- ============================================================

WITH snapshot_tables AS (
    SELECT 'snap_customers'::TEXT AS snapshot_table, customer_id AS key, dbt_scd_id, dbt_valid_from, dbt_valid_to
    FROM snapshots.snap_customers
    UNION ALL
    SELECT 'snap_drivers', driver_id, dbt_scd_id, dbt_valid_from, dbt_valid_to
    FROM snapshots.snap_drivers
    UNION ALL
    SELECT 'snap_trucks', truck_id, dbt_scd_id, dbt_valid_from, dbt_valid_to
    FROM snapshots.snap_trucks
)
SELECT
    snapshot_table,
    key,
    COUNT(*) AS version_count,
    COUNT(*) FILTER (WHERE dbt_valid_to IS NOT NULL) AS historical_version_count,
    MIN(dbt_valid_from) AS first_seen_at,
    MAX(dbt_valid_from) AS last_change_at,
    MAX(dbt_valid_to) AS last_closed_at,
    BOOL_OR(dbt_valid_to IS NULL) AS has_current_version,
    MAX(CASE WHEN dbt_valid_to IS NULL THEN dbt_scd_id END) AS current_dbt_scd_id
FROM snapshot_tables
GROUP BY snapshot_table, key
ORDER BY version_count DESC, last_change_at DESC, snapshot_table, key;
