-- ============================================================
-- Script Name : 05_lp_list_scd2_integrity_violations.sql
-- Purpose     : List SCD2 integrity violations across every table
--               in the snapshots schema.
-- Output      : snapshot_table, key, dbt_scd_id, violation, dbt_valid_from, dbt_valid_to.
-- Checks      : 1. dbt_valid_from is null
--               2. dbt_valid_to <= dbt_valid_from
--               3. dbt_valid_to <> next version dbt_valid_from
--               4. dbt_scd_id is null
--               5. dbt_updated_at is null
--               6. multiple current versions per key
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
sequenced AS (
    SELECT
        *,
        LEAD(dbt_valid_from) OVER (PARTITION BY snapshot_table, key ORDER BY dbt_valid_from, dbt_scd_id) AS next_valid_from
    FROM snapshot_tables
)
SELECT snapshot_table, key, dbt_scd_id, 'dbt_valid_from_is_null'::TEXT AS violation, NULL::TIMESTAMP AS dbt_valid_from, NULL::TIMESTAMP AS dbt_valid_to
FROM sequenced
WHERE dbt_valid_from IS NULL

UNION ALL

SELECT snapshot_table, key, dbt_scd_id, 'dbt_valid_to_before_or_equal_valid_from', dbt_valid_from, dbt_valid_to
FROM sequenced
WHERE dbt_valid_to IS NOT NULL
  AND dbt_valid_from IS NOT NULL
  AND dbt_valid_to <= dbt_valid_from

UNION ALL

SELECT snapshot_table, key, dbt_scd_id, 'dbt_valid_to_does_not_match_next_version', dbt_valid_from, dbt_valid_to
FROM sequenced
WHERE dbt_valid_to IS NOT NULL
  AND next_valid_from IS NOT NULL
  AND dbt_valid_to <> next_valid_from

UNION ALL

SELECT snapshot_table, key, dbt_scd_id, 'dbt_scd_id_is_null', dbt_valid_from, dbt_valid_to
FROM sequenced
WHERE dbt_scd_id IS NULL

UNION ALL

SELECT snapshot_table, key, dbt_scd_id, 'dbt_updated_at_is_null', dbt_valid_from, dbt_valid_to
FROM sequenced
WHERE dbt_updated_at IS NULL

UNION ALL

SELECT snapshot_table, key, NULL::TEXT, 'multiple_current_versions', NULL::TIMESTAMP, NULL::TIMESTAMP
FROM snapshot_tables
WHERE dbt_valid_to IS NULL
GROUP BY snapshot_table, key
HAVING COUNT(*) > 1

ORDER BY snapshot_table, key, violation;
