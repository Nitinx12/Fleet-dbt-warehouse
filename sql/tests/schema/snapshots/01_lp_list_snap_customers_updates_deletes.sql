-- ============================================================
-- Script Name : 01_lp_list_snap_customers_updates_deletes.sql
-- Purpose     : List updated and deleted records in snapshots.snap_customers
--               (dbt SCD2 change feed).
-- Output      : change_type, customer_id, changed_at, dbt_scd_id, dbt_valid_from,
--               dbt_valid_to, version_num, changed_columns, previous_record, current_record.
-- Note        : updated = version after first whose recorded row differs from
--               previous version; deleted = key whose latest version has
--               dbt_valid_to set (no current version).
-- ============================================================

WITH raw AS (
    SELECT
        t.*,
        TO_JSONB(t.*) - ARRAY['dbt_scd_id', 'dbt_updated_at', 'dbt_valid_from', 'dbt_valid_to'] AS record
    FROM snapshots.snap_customers t
),
versioned AS (
    SELECT
        *,
        LAG(record) OVER snapshot_window AS previous_record,
        ROW_NUMBER() OVER snapshot_window AS version_num,
        ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY dbt_valid_from DESC, dbt_scd_id DESC) AS version_num_desc
    FROM raw
    WINDOW snapshot_window AS (PARTITION BY customer_id ORDER BY dbt_valid_from, dbt_scd_id)
),
changes AS (
    SELECT
        *,
        COALESCE(
            (
                SELECT ARRAY_AGG(k ORDER BY k)
                FROM JSONB_OBJECT_KEYS(record) k
                WHERE k <> 'customer_id'
                  AND record -> k IS DISTINCT FROM previous_record -> k
            ),
            ARRAY[]::TEXT[]
        ) AS changed_columns
    FROM versioned
)
SELECT
    'updated'::TEXT AS change_type,
    customer_id,
    dbt_valid_from AS changed_at,
    dbt_scd_id,
    dbt_valid_from,
    dbt_valid_to,
    version_num,
    changed_columns,
    previous_record,
    record AS current_record
FROM changes
WHERE version_num > 1
  AND record IS DISTINCT FROM previous_record

UNION ALL

SELECT
    'deleted'::TEXT AS change_type,
    customer_id,
    dbt_valid_to AS changed_at,
    dbt_scd_id,
    dbt_valid_from,
    dbt_valid_to,
    version_num,
    ARRAY[]::TEXT[] AS changed_columns,
    previous_record,
    record AS current_record
FROM changes
WHERE version_num_desc = 1
  AND dbt_valid_to IS NOT NULL

ORDER BY changed_at DESC, customer_id;
