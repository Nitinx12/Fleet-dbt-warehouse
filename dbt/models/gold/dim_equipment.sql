{{ config(
    materialized = 'table',
    indexes      = [
        {'columns': ['equipment_key'],  'unique': true},
        {'columns': ['equipment_id'],   'unique': true},
        {'columns': ['equipment_type']}
    ],
    tags         = ['gold', 'dimension']
) }}

-- Replaces dim_trucks + dim_trailers. One current row per piece of equipment (Type 1).
-- equipment_type ('Truck' / 'Trailer') tells them apart. Facts use this as a role-playing
-- dimension: truck_key and trailer_key both point here.
--
-- Attribute convention:
--   'N/A'     = the attribute does not apply to this equipment type (e.g. fuel_type on a trailer)
--   'Unknown' = it applies but the source value is missing
--
-- Assumes truck_id and trailer_id never collide; the unique test on equipment_id enforces it.
-- age_years is recomputed here so it stays correct for rows silver has not re-ingested.

WITH trucks AS (
    SELECT
        truck_id::TEXT                  AS equipment_id,
        'Truck'::TEXT                   AS equipment_type,
        unit_number::INTEGER            AS equipment_number,
        make,
        NULL::TEXT                      AS trailer_type,
        model_year,
        vin,
        acquisition_date,
        status,
        fuel_type,
        tank_capacity_gallons,
        acquisition_mileage,
        home_terminal,
        NULL::INTEGER                   AS length_feet,
        NULL::TEXT                      AS current_location,
        silver_loaded_at
    FROM {{ ref('trucks') }}
),
trailers AS (
    SELECT
        trailer_id::TEXT                AS equipment_id,
        'Trailer'::TEXT                 AS equipment_type,
        trailer_number::INTEGER         AS equipment_number,
        NULL::TEXT                      AS make,
        trailer_type,
        model_year,
        vin,
        acquisition_date,
        status,
        NULL::TEXT                      AS fuel_type,
        NULL::INTEGER                   AS tank_capacity_gallons,
        NULL::INTEGER                   AS acquisition_mileage,
        NULL::TEXT                      AS home_terminal,
        length_feet,
        current_location,
        silver_loaded_at
    FROM {{ ref('trailers') }}
),
equipment AS (
    SELECT * FROM trucks
    UNION ALL
    SELECT * FROM trailers
),
derived AS (
    SELECT
        equipment.*,
        EXTRACT(YEAR FROM CURRENT_DATE)::INT - model_year           AS age_years_current
    FROM equipment
),
modelled AS (
    SELECT
        {{ gold_key('equipment_id') }}                              AS equipment_key,
        equipment_id,
        equipment_type,
        equipment_number,
        CASE WHEN equipment_type = 'Truck'   THEN COALESCE(make, 'Unknown')
             ELSE 'N/A' END                                         AS make,
        CASE WHEN equipment_type = 'Trailer' THEN COALESCE(trailer_type, 'Unknown')
             ELSE 'N/A' END                                         AS trailer_type,
        model_year,
        vin,
        acquisition_date,
        COALESCE(status, 'Unknown')                                 AS status,
        (status = 'Active')                                         AS is_available,
        age_years_current                                           AS age_years,
        CASE
            WHEN age_years_current IS NULL THEN 'Unknown'
            WHEN age_years_current <= 2    THEN '0-2 years'
            WHEN age_years_current <= 5    THEN '3-5 years'
            WHEN age_years_current <= 10   THEN '6-10 years'
            ELSE '11+ years'
        END                                                         AS age_band,
        CASE WHEN equipment_type = 'Truck'   THEN COALESCE(fuel_type, 'Unknown')
             ELSE 'N/A' END                                         AS fuel_type,
        tank_capacity_gallons,
        acquisition_mileage,
        CASE WHEN equipment_type = 'Truck'   THEN COALESCE(home_terminal, 'Unknown')
             ELSE 'N/A' END                                         AS home_terminal,
        length_feet,
        CASE WHEN equipment_type = 'Trailer' THEN COALESCE(current_location, 'Unknown')
             ELSE 'N/A' END                                         AS current_location,
        silver_loaded_at,
        {{ gold_build_timestamp() }}                                AS gold_loaded_at
    FROM derived
)
SELECT
    equipment_key,
    equipment_id,
    equipment_type,
    equipment_number,
    make,
    trailer_type,
    model_year,
    vin,
    acquisition_date,
    status,
    is_available,
    age_years,
    age_band,
    fuel_type,
    tank_capacity_gallons,
    acquisition_mileage,
    home_terminal,
    length_feet,
    current_location,
    silver_loaded_at,
    gold_loaded_at
FROM modelled

UNION ALL

SELECT
    {{ gold_unknown_key() }}, '-1', 'Unknown', NULL, 'Unknown', 'Unknown', NULL, NULL, NULL,
    'Unknown', NULL, NULL, 'Unknown', 'Unknown', NULL, NULL, 'Unknown', NULL, 'Unknown',
    NULL, {{ gold_build_timestamp() }}
