-- depends_on: {{ source('ingestion_audit', 'v_latest_source_deletion') }}
{{ config(
    materialized         = 'incremental',
    incremental_strategy = 'reconcile_deletes',
    unique_key           = 'event_key',
    on_schema_change     = 'fail',
    indexes              = [
        {'columns': ['event_key'], 'unique': true},
        {'columns': ['event_date_key']},
        {'columns': ['truck_key']},
        {'columns': ['driver_key']},
        {'columns': ['event_category', 'silver_loaded_at']}
    ],
    tags                 = ['gold', 'fact', 'incremental']
) }}

-- Replaces fct_fuel_purchases + fct_maintenance + fct_safety_incidents.
-- Grain: one row per fleet event: a fuel purchase, a maintenance work order or a safety incident.
-- event_category says which (Fuel / Maintenance / Safety); event_type is the sub-type
-- ('Fuel Purchase', maintenance_type, incident_type).
-- Dimensions: dim_equipment (truck role), dim_drivers, dim_date (event date); trip_id is degenerate.
-- Maintenance has no driver, so its driver_key is the Unknown member.
-- Measures that do not apply to a category are NULL (unknown / not applicable), never 0.
--
-- event_cost is the one cross-category measure:
--   Fuel -> total_cost, Maintenance -> total_cost, Safety -> total_damage_cost.
-- Always filter or group by event_category before using category-specific measures
-- (gallons, labour_*, *_damage_cost, claim_amount).
-- Additive: gallons, event_cost, labour_hours, labour_cost, parts_cost, downtime_hours,
--           vehicle/cargo damage, claim_amount. Non-additive: price_per_gallon (use
--           SUM(event_cost) / SUM(gallons)), labour_cost_per_hour, odometer_reading.
-- PII: fuel_card_number is masked to its last 4 characters; the incident free-text description
--      is intentionally excluded.
--
-- Incremental: each category has its own watermark, so one silver table loading later than
-- another can never cause rows to be skipped.

WITH events AS (

    SELECT
        'Fuel'::TEXT                                AS event_category,
        fuel_purchase_id                            AS source_record_id,
        trip_id,
        truck_id,
        driver_id,
        purchase_date::TIMESTAMP                    AS event_datetime,
        'Fuel Purchase'::TEXT                       AS event_type,
        NULL::TEXT                                  AS service_description,
        location_city,
        location_state,
        fuel_card_number,
        gallons,
        price_per_gallon,
        NULL::NUMERIC                               AS odometer_reading,
        NULL::NUMERIC                               AS labour_hours,
        NULL::NUMERIC                               AS labour_cost,
        NULL::NUMERIC                               AS parts_cost,
        NULL::NUMERIC                               AS downtime_hours,
        NULL::NUMERIC                               AS labour_cost_per_hour,
        NULL::NUMERIC                               AS vehicle_damage_cost,
        NULL::NUMERIC                               AS cargo_damage_cost,
        NULL::NUMERIC                               AS claim_amount,
        total_cost                                  AS event_cost,
        calculated_total_cost,
        is_total_cost_consistent,
        NULL::BOOLEAN                               AS at_fault_flag,
        NULL::BOOLEAN                               AS injury_flag,
        NULL::BOOLEAN                               AS preventable_flag,
        NULL::BOOLEAN                               AS has_claim,
        silver_loaded_at
    FROM {{ ref('fuel_purchases') }}
    {% if is_incremental() %}
    WHERE {{ source_deletion_pending() }} OR silver_loaded_at > (
        SELECT COALESCE(MAX(silver_loaded_at), '1900-01-01'::TIMESTAMPTZ)
        FROM {{ this }} WHERE event_category = 'Fuel'
    )
    {% endif %}

    UNION ALL

    SELECT
        'Maintenance'::TEXT                         AS event_category,
        maintenance_id                              AS source_record_id,
        NULL::TEXT                                  AS trip_id,
        truck_id,
        NULL::TEXT                                  AS driver_id,
        maintenance_date::TIMESTAMP                 AS event_datetime,
        maintenance_type                            AS event_type,
        service_description,
        facility_location                           AS location_city,
        NULL::TEXT                                  AS location_state,
        NULL::TEXT                                  AS fuel_card_number,
        NULL::NUMERIC                               AS gallons,
        NULL::NUMERIC                               AS price_per_gallon,
        odometer_reading,
        labour_hours,
        labour_cost,
        parts_cost,
        downtime_hours,
        labour_cost_per_hour,
        NULL::NUMERIC                               AS vehicle_damage_cost,
        NULL::NUMERIC                               AS cargo_damage_cost,
        NULL::NUMERIC                               AS claim_amount,
        total_cost                                  AS event_cost,
        calculated_total_cost,
        is_total_cost_consistent,
        NULL::BOOLEAN                               AS at_fault_flag,
        NULL::BOOLEAN                               AS injury_flag,
        NULL::BOOLEAN                               AS preventable_flag,
        NULL::BOOLEAN                               AS has_claim,
        silver_loaded_at
    FROM {{ ref('maintenance_records') }}
    {% if is_incremental() %}
    WHERE {{ source_deletion_pending() }} OR silver_loaded_at > (
        SELECT COALESCE(MAX(silver_loaded_at), '1900-01-01'::TIMESTAMPTZ)
        FROM {{ this }} WHERE event_category = 'Maintenance'
    )
    {% endif %}

    UNION ALL

    SELECT
        'Safety'::TEXT                              AS event_category,
        incident_id                                 AS source_record_id,
        trip_id,
        truck_id,
        driver_id,
        incident_date::TIMESTAMP                    AS event_datetime,
        incident_type                               AS event_type,
        NULL::TEXT                                  AS service_description,
        location_city,
        location_state,
        NULL::TEXT                                  AS fuel_card_number,
        NULL::NUMERIC                               AS gallons,
        NULL::NUMERIC                               AS price_per_gallon,
        NULL::NUMERIC                               AS odometer_reading,
        NULL::NUMERIC                               AS labour_hours,
        NULL::NUMERIC                               AS labour_cost,
        NULL::NUMERIC                               AS parts_cost,
        NULL::NUMERIC                               AS downtime_hours,
        NULL::NUMERIC                               AS labour_cost_per_hour,
        vehicle_damage_cost,
        cargo_damage_cost,
        claim_amount,
        total_damage_cost                           AS event_cost,
        NULL::NUMERIC                               AS calculated_total_cost,
        NULL::BOOLEAN                               AS is_total_cost_consistent,
        at_fault_flag,
        injury_flag,
        preventable_flag,
        has_claim,
        silver_loaded_at
    FROM {{ ref('safety_incidents') }}
    {% if is_incremental() %}
    WHERE {{ source_deletion_pending() }} OR silver_loaded_at > (
        SELECT COALESCE(MAX(silver_loaded_at), '1900-01-01'::TIMESTAMPTZ)
        FROM {{ this }} WHERE event_category = 'Safety'
    )
    {% endif %}

),
keyed AS (
    -- namespaced so ids from different source tables can never collide
    SELECT
        events.*,
        event_category || ':' || source_record_id   AS event_id
    FROM events
)
SELECT
    {{ gold_key('event_id') }}                                      AS event_key,
    event_id,
    event_category,
    source_record_id,
    trip_id,                                                        -- degenerate dimension

    {{ gold_dimension_key('event.truck_id', 'dim_equipment', 'equipment_key', 'Truck') }}                                      AS truck_key,
    {{ gold_dimension_key('event.driver_id', 'dim_drivers', 'driver_key') }}                                     AS driver_key,
    {{ gold_date_key('event_datetime') }}                           AS event_date_key,

    COALESCE(event_type, 'Unknown')                                 AS event_type,
    event_datetime,
    service_description,
    location_city,
    location_state,
    {{ gold_mask_tail('fuel_card_number') }}                        AS fuel_card_masked,

    gallons::NUMERIC(10, 4)                                         AS gallons,
    price_per_gallon::NUMERIC(10, 4)                                AS price_per_gallon,
    odometer_reading::NUMERIC(12, 1)                                AS odometer_reading,
    labour_hours::NUMERIC(8, 2)                                     AS labour_hours,
    labour_cost::NUMERIC(12, 2)                                     AS labour_cost,
    parts_cost::NUMERIC(12, 2)                                      AS parts_cost,
    downtime_hours::NUMERIC(8, 2)                                   AS downtime_hours,
    labour_cost_per_hour::numeric(12, 2)                            AS labour_cost_per_hour,
    vehicle_damage_cost::NUMERIC(12, 2)                             AS vehicle_damage_cost,
    cargo_damage_cost::NUMERIC(12, 2)                               AS cargo_damage_cost,
    claim_amount::NUMERIC(12, 2)                                    AS claim_amount,
    event_cost,
    calculated_total_cost::numeric(12, 2)                           AS calculated_total_cost,
    is_total_cost_consistent,

    at_fault_flag,
    injury_flag,
    preventable_flag,
    has_claim,

    silver_loaded_at,
    {{ gold_build_timestamp() }}                                    AS gold_loaded_at
FROM keyed AS event
