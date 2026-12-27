-- depends_on: {{ source('ingestion_audit', 'v_latest_source_deletion') }}
{{ config(
    materialized         = 'incremental',
    incremental_strategy = 'reconcile_deletes',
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
-- Grain: one row per load, with trip measures summed; a trip with no load gets its own row.
-- The latest trip supplies dimensions and status; non-additive rates are derived from totals.

WITH trips_ranked AS (
    SELECT
        t.*,
        COALESCE(t.load_id, t.trip_id) AS trip_group_id,
        ROW_NUMBER() OVER (
            PARTITION BY COALESCE(t.load_id, t.trip_id)
            ORDER BY t.dispatch_date DESC NULLS LAST, t.trip_id DESC
        ) AS trip_rank
    FROM {{ ref('trips') }} AS t
),
trip_rollup AS (
    SELECT
        MAX(load_id)                            AS load_id,
        MIN(trip_group_id)                      AS trip_group_id,
        CASE WHEN COUNT(*) = 1 THEN MIN(trip_id) END AS trip_id,
        MAX(CASE WHEN trip_rank = 1 THEN driver_id END) AS driver_id,
        MAX(CASE WHEN trip_rank = 1 THEN truck_id END) AS truck_id,
        MAX(CASE WHEN trip_rank = 1 THEN trailer_id END) AS trailer_id,
        MAX(CASE WHEN trip_rank = 1 THEN dispatch_date END) AS dispatch_date,
        MAX(CASE WHEN trip_rank = 1 THEN trip_status END) AS trip_status,
        SUM(actual_distance_miles)::INTEGER     AS actual_distance_miles,
        SUM(actual_duration_hours)              AS actual_duration_hours,
        SUM(fuel_gallons_used)                  AS fuel_gallons_used,
        SUM(idle_time_hours)                    AS idle_time_hours,
        ROUND(
            SUM(actual_distance_miles)::NUMERIC / NULLIF(SUM(fuel_gallons_used), 0), 4
        )::NUMERIC(10,4)                        AS average_mpg,
        ROUND(
            SUM(actual_distance_miles)::NUMERIC / NULLIF(SUM(fuel_gallons_used), 0), 4
        )                                       AS calculated_mpg,
        BOOL_AND(is_mpg_consistent)             AS is_mpg_consistent,
        ROUND(
            SUM(idle_time_hours) / NULLIF(SUM(actual_duration_hours), 0), 4
        )                                       AS idle_share_of_duration,
        MAX(silver_loaded_at)                   AS silver_loaded_at
    FROM trips_ranked
    GROUP BY trip_group_id
),
shipments AS (
    SELECT
        COALESCE(l.load_id, tr.load_id, tr.trip_id)                 AS shipment_id,
        l.load_id,
        tr.trip_id,
        l.customer_id,
        l.route_id,
        tr.driver_id,
        tr.truck_id,
        tr.trailer_id,
        l.load_date,
        tr.dispatch_date,
        l.load_type,
        l.load_status,
        l.booking_type,
        tr.trip_status,
        tr.trip_group_id IS NOT NULL          AS has_trip,
        l.weight_lbs,
        l.pieces,
        l.revenue,
        l.fuel_surcharge,
        l.accessorial_charges,
        l.total_charges,
        tr.actual_distance_miles,
        tr.actual_duration_hours,
        tr.fuel_gallons_used,
        tr.idle_time_hours,
        tr.average_mpg,
        tr.calculated_mpg,
        tr.is_mpg_consistent,
        tr.idle_share_of_duration,
        GREATEST(l.silver_loaded_at, tr.silver_loaded_at)           AS source_loaded_at
    FROM {{ ref('loads') }} AS l
    FULL OUTER JOIN trip_rollup AS tr
        ON tr.load_id = l.load_id
    {% if is_incremental() %}
    WHERE GREATEST(l.silver_loaded_at, tr.silver_loaded_at) > {{ gold_watermark() }}
    {% endif %}
)
SELECT
    {{ gold_key('shipment_id') }}                                   AS shipment_key,
    load_id,                                                        -- degenerate dimensions
    trip_id,

    {{ gold_dimension_key('shipment.customer_id', 'dim_customers', 'customer_key') }}                                   AS customer_key,
    {{ gold_dimension_key('shipment.route_id', 'dim_routes', 'route_key') }}                                      AS route_key,
    {{ gold_dimension_key('shipment.driver_id', 'dim_drivers', 'driver_key') }}                                     AS driver_key,
    {{ gold_dimension_key('shipment.truck_id', 'dim_equipment', 'equipment_key', 'Truck') }}                                      AS truck_key,
    {{ gold_dimension_key('shipment.trailer_id', 'dim_equipment', 'equipment_key', 'Trailer') }}                                    AS trailer_key,
    {{ gold_date_key('load_date') }}                                AS load_date_key,
    {{ gold_date_key('dispatch_date') }}                            AS dispatch_date_key,

    COALESCE(load_type, 'Unknown')                                  AS load_type,
    COALESCE(load_status, 'Unknown')                                AS load_status,
    COALESCE(booking_type, 'Unknown')                               AS booking_type,
    COALESCE(trip_status, 'Unknown')                                AS trip_status,
    (load_status = 'Cancelled')                                     AS is_cancelled,
    has_trip,

    weight_lbs,
    pieces,
    revenue::NUMERIC(12, 2)                                         AS revenue,
    fuel_surcharge::NUMERIC(10, 4)                                  AS fuel_surcharge,
    accessorial_charges::NUMERIC(12, 2)                             AS accessorial_charges,
    total_charges,

    actual_distance_miles,
    actual_duration_hours::NUMERIC(10, 4)                           AS actual_duration_hours,
    fuel_gallons_used::NUMERIC(10, 4)                               AS fuel_gallons_used,
    idle_time_hours::NUMERIC(10, 4)                                 AS idle_time_hours,
    average_mpg::NUMERIC(10, 4)                                     AS average_mpg,
    calculated_mpg::numeric(10, 4)                                  AS calculated_mpg,
    is_mpg_consistent,
    idle_share_of_duration::numeric(6, 4)                           AS idle_share_of_duration,
    ROUND(
        actual_distance_miles / NULLIF(actual_duration_hours, 0), 2
    )::numeric(10, 2)                                               AS average_speed_mph,

    source_loaded_at                                                AS silver_loaded_at,
    {{ gold_build_timestamp() }}                                    AS gold_loaded_at
FROM shipments AS shipment
