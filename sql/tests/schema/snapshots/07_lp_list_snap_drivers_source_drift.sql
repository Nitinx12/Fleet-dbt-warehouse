-- ============================================================
-- Script Name : 07_lp_list_snap_drivers_source_drift.sql
-- Purpose     : List snapshot source drift in snapshots.snap_drivers
--               vs silver.drivers: keys and checked attributes.
-- Output      : driver_id, drift_type, changed_columns.
-- Checks      : 1. missing_in_snapshot: key in silver, no current snapshot version
--               2. missing_in_source: current snapshot version, key not in silver
--               3. attribute_drift: checked attribute differs between silver and snapshot
-- Note        : checked attributes = dbt check_cols: hire_date, termination_date,
--               license_state, home_terminal, employment_status, cdl_class,
--               years_experience (see dbt/snapshots/snap_drivers.sql).
-- ============================================================

WITH current_snapshot AS (
    SELECT * FROM snapshots.snap_drivers WHERE dbt_valid_to IS NULL
),
drift AS (
    SELECT
        s.driver_id,
        'missing_in_snapshot'::TEXT AS drift_type,
        ARRAY[]::TEXT[] AS changed_columns
    FROM silver.drivers s
    LEFT JOIN current_snapshot c ON c.driver_id = s.driver_id
    WHERE c.driver_id IS NULL

    UNION ALL

    SELECT
        c.driver_id,
        'missing_in_source',
        ARRAY[]::TEXT[]
    FROM current_snapshot c
    LEFT JOIN silver.drivers s ON s.driver_id = c.driver_id
    WHERE s.driver_id IS NULL

    UNION ALL

    SELECT
        s.driver_id,
        'attribute_drift',
        ARRAY_REMOVE(
            ARRAY[
                CASE WHEN s.hire_date IS DISTINCT FROM c.hire_date THEN 'hire_date' END,
                CASE WHEN s.termination_date IS DISTINCT FROM c.termination_date THEN 'termination_date' END,
                CASE WHEN s.license_state IS DISTINCT FROM c.license_state THEN 'license_state' END,
                CASE WHEN s.home_terminal IS DISTINCT FROM c.home_terminal THEN 'home_terminal' END,
                CASE WHEN s.employment_status IS DISTINCT FROM c.employment_status THEN 'employment_status' END,
                CASE WHEN s.cdl_class IS DISTINCT FROM c.cdl_class THEN 'cdl_class' END,
                CASE WHEN s.years_experience IS DISTINCT FROM c.years_experience THEN 'years_experience' END
            ],
            NULL
        )
    FROM silver.drivers s
    JOIN current_snapshot c ON c.driver_id = s.driver_id
    WHERE s.hire_date IS DISTINCT FROM c.hire_date
       OR s.termination_date IS DISTINCT FROM c.termination_date
       OR s.license_state IS DISTINCT FROM c.license_state
       OR s.home_terminal IS DISTINCT FROM c.home_terminal
       OR s.employment_status IS DISTINCT FROM c.employment_status
       OR s.cdl_class IS DISTINCT FROM c.cdl_class
       OR s.years_experience IS DISTINCT FROM c.years_experience
)
SELECT driver_id, drift_type, changed_columns
FROM drift
ORDER BY drift_type, driver_id;
