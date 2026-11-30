{{ config(
    materialized         = 'incremental',
    incremental_strategy = 'delete+insert',
    unique_key           = 'shipment_key',
    on_schema_change     = 'fail',
    indexes              = [
        {'columns': ['shipment_key'], 'unique': true},
        {'columns': ['load_date_key']},
        {'columns': ['dispatch_date_key']},
        {'columns': ['customer_key']},
        {'columns': ['route_key']},
        {'columns': ['driver_key']},
        {'columns': ['truck_key']}
    ],
    tags                 = ['gold', 'fact', 'incremental']
) }}

-- Replaces fct_loads + fct_trips.
-- Grain: one row per load, carrying the commercial measures (revenue, charges) and the
-- operational measures of its trip (distance, fuel, idle). A load that has no trip yet
-- (booked / cancelled) keeps its row with trip measures NULL. A trip that has no load
-- (e.g. repositioning) gets its own row with load measures NULL.
--
-- This only works because load -> trip is 1:1. The unique tests on load_id and trip_id
-- guard that; if a load ever gets several trips, split this back into two facts.
--
-- Dimensions: dim_customers, dim_routes, dim_drivers, dim_equipment (truck AND trailer roles),
--             dim_date (load date and dispatch date).
-- Additive: weight, pieces, revenue, surcharges, total_charges, distance, duration, fuel, idle hours.
-- Non-additive: MPG, speed, idle share (use ratios of sums, never an average of ratios).
-- NULL measures stay NULL (unknown), never 0.

WITH shipments AS (
    SELECT
        COALESCE(l.load_id, t.load_id, t.trip_id)                   AS shipment_id,
        COALESCE(l.load_id, t.load_id)                              AS load_id,
        t.trip_id,
        l.customer_id,
        l.route_id,
        t.driver_id,
        t.truck_id,
        t.trailer_id,
        l.load_date,
        t.dispatch_date,
        l.load_type,
        l.load_status,
        l.booking_type,
        t.trip_status,
        l.weight_lbs,
        l.pieces,
        l.revenue,
        l.fuel_surcharge,
        l.accessorial_charges,
        l.total_charges,
        t.actual_distance_miles,
        t.actual_duration_hours,
        t.fuel_gallons_used,
        t.idle_time_hours,
        t.average_mpg,
        t.calculated_mpg,
        t.is_mpg_consistent,
        t.idle_share_of_duration,
        GREATEST(l.silver_loaded_at, t.silver_loaded_at)            AS source_loaded_at
    FROM {{ ref('loads') }} AS l
    FULL OUTER JOIN {{ ref('trips') }} AS t
        ON t.load_id = l.load_id
    {% if is_incremental() %}
    WHERE l.silver_loaded_at > {{ gold_watermark() }}
       OR t.silver_loaded_at > {{ gold_watermark() }}
    {% endif %}
)
SELECT
    {{ gold_key('shipment_id') }}                                   AS shipment_key,
    load_id,                                                        -- degenerate dimensions
    trip_id,

    {{ gold_key('customer_id') }}                                   AS customer_key,
    {{ gold_key('route_id') }}                                      AS route_key,
    {{ gold_key('driver_id') }}                                     AS driver_key,
    {{ gold_key('truck_id') }}                                      AS truck_key,
    {{ gold_key('trailer_id') }}                                    AS trailer_key,
    {{ gold_date_key('load_date') }}                                AS load_date_key,
    {{ gold_date_key('dispatch_date') }}                            AS dispatch_date_key,

    COALESCE(load_type, 'Unknown')                                  AS load_type,
    COALESCE(load_status, 'Unknown')                                AS load_status,
    COALESCE(booking_type, 'Unknown')                               AS booking_type,
    COALESCE(trip_status, 'Unknown')                                AS trip_status,
    (load_status = 'Cancelled')                                     AS is_cancelled,
    (trip_id IS NOT NULL)                                           AS has_trip,

    weight_lbs,
    pieces,
    revenue,
    fuel_surcharge,
    accessorial_charges,
    total_charges,

    actual_distance_miles,
    actual_duration_hours,
    fuel_gallons_used,
    idle_time_hours,
    average_mpg,
    calculated_mpg,
    is_mpg_consistent,
    idle_share_of_duration,
    ROUND(actual_distance_miles / NULLIF(actual_duration_hours, 0), 2)
                                                                    AS average_speed_mph,

    source_loaded_at                                                AS silver_loaded_at,
    {{ gold_build_timestamp() }}                                    AS gold_loaded_at
FROM shipments
