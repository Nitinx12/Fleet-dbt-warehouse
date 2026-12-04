-- ============================================================
-- Script Name : 08_lp_list_snap_trucks_source_drift.sql
-- Purpose     : List snapshot source drift in snapshots.snap_trucks
--               vs silver.trucks: keys and checked attributes.
-- Output      : truck_id, drift_type, changed_columns.
-- Checks      : 1. missing_in_snapshot: key in silver, no current snapshot version
--               2. missing_in_source: current snapshot version, key not in silver
--               3. attribute_drift: checked attribute differs between silver and snapshot
-- Note        : checked attributes = dbt check_cols: unit_number, make, model_year,
--               vin, acquisition_date, acquisition_mileage, fuel_type,
--               tank_capacity_gallons, status, home_terminal
--               (see dbt/snapshots/snap_trucks.sql).
-- ============================================================

WITH current_snapshot AS (
    SELECT * FROM snapshots.snap_trucks WHERE dbt_valid_to IS NULL
),
drift AS (
    SELECT
        s.truck_id,
        'missing_in_snapshot'::TEXT AS drift_type,
        ARRAY[]::TEXT[] AS changed_columns
    FROM silver.trucks s
    LEFT JOIN current_snapshot c ON c.truck_id = s.truck_id
    WHERE c.truck_id IS NULL

    UNION ALL

    SELECT
        c.truck_id,
        'missing_in_source',
        ARRAY[]::TEXT[]
    FROM current_snapshot c
    LEFT JOIN silver.trucks s ON s.truck_id = c.truck_id
    WHERE s.truck_id IS NULL

    UNION ALL

    SELECT
        s.truck_id,
        'attribute_drift',
        ARRAY_REMOVE(
            ARRAY[
                CASE WHEN s.unit_number IS DISTINCT FROM c.unit_number THEN 'unit_number' END,
                CASE WHEN s.make IS DISTINCT FROM c.make THEN 'make' END,
                CASE WHEN s.model_year IS DISTINCT FROM c.model_year THEN 'model_year' END,
                CASE WHEN s.vin IS DISTINCT FROM c.vin THEN 'vin' END,
                CASE WHEN s.acquisition_date IS DISTINCT FROM c.acquisition_date THEN 'acquisition_date' END,
                CASE WHEN s.acquisition_mileage IS DISTINCT FROM c.acquisition_mileage THEN 'acquisition_mileage' END,
                CASE WHEN s.fuel_type IS DISTINCT FROM c.fuel_type THEN 'fuel_type' END,
                CASE WHEN s.tank_capacity_gallons IS DISTINCT FROM c.tank_capacity_gallons THEN 'tank_capacity_gallons' END,
                CASE WHEN s.status IS DISTINCT FROM c.status THEN 'status' END,
                CASE WHEN s.home_terminal IS DISTINCT FROM c.home_terminal THEN 'home_terminal' END
            ],
            NULL
        )
    FROM silver.trucks s
    JOIN current_snapshot c ON c.truck_id = s.truck_id
    WHERE s.unit_number IS DISTINCT FROM c.unit_number
       OR s.make IS DISTINCT FROM c.make
       OR s.model_year IS DISTINCT FROM c.model_year
       OR s.vin IS DISTINCT FROM c.vin
       OR s.acquisition_date IS DISTINCT FROM c.acquisition_date
       OR s.acquisition_mileage IS DISTINCT FROM c.acquisition_mileage
       OR s.fuel_type IS DISTINCT FROM c.fuel_type
       OR s.tank_capacity_gallons IS DISTINCT FROM c.tank_capacity_gallons
       OR s.status IS DISTINCT FROM c.status
       OR s.home_terminal IS DISTINCT FROM c.home_terminal
)
SELECT truck_id, drift_type, changed_columns
FROM drift
ORDER BY drift_type, truck_id;
