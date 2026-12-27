-- Reconcile fact measures by event month and across all dates.
\set ON_ERROR_STOP on
begin isolation level repeatable read read only;
set local timezone = 'UTC';
set local statement_timeout = '120s';

with measures(layer, subject, record_key, month, money, miles, gallons, logical_rows) as (
    select 'bronze', 'load', load_id::text,
           date_trunc('month', nullif(load_date::text, '')::timestamp)::date,
           (revenue)::numeric, null::numeric, null::numeric, 1::bigint
    from bronze.mysql__loads
    union all
    select 'silver', 'load', load_id::text,
           date_trunc('month', nullif(load_date::text, '')::timestamp)::date,
           (revenue)::numeric, null::numeric, null::numeric, 1::bigint
    from :"silver".loads
    union all
    select 'bronze', 'trip', trip_id::text,
           date_trunc('month', nullif(dispatch_date::text, '')::timestamp)::date,
           (null)::numeric, actual_distance_miles::numeric, fuel_gallons_used::numeric, 1::bigint
    from bronze.mysql__trips
    union all
    select 'silver', 'trip', trip_id::text,
           date_trunc('month', nullif(dispatch_date::text, '')::timestamp)::date,
           (null)::numeric, actual_distance_miles::numeric, fuel_gallons_used::numeric, 1::bigint
    from :"silver".trips
    union all
    select 'silver (truck MPG input)', 'trip', trip_id::text,
           date_trunc('month', dispatch_date::timestamp)::date,
           null, actual_distance_miles, case
               when fuel_gallons_used > 0 and actual_distance_miles is not null then fuel_gallons_used
           end, 1
    from :"silver".trips
    union all
    select 'bronze', 'fuel', fuel_purchase_id::text,
           date_trunc('month', nullif(purchase_date::text, '')::timestamp)::date,
           (total_cost)::numeric, null::numeric, gallons::numeric, 1::bigint
    from bronze.mysql__fuel_purchases
    union all
    select 'silver', 'fuel', fuel_purchase_id::text,
           date_trunc('month', nullif(purchase_date::text, '')::timestamp)::date,
           (total_cost)::numeric, null::numeric, gallons::numeric, 1::bigint
    from :"silver".fuel_purchases
    union all
    select 'bronze', 'maintenance', maintenance_id::text,
           date_trunc('month', nullif(maintenance_date::text, '')::timestamp)::date,
           (total_cost)::numeric, null::numeric, null::numeric, 1::bigint
    from bronze.mongo__maintenance_records
    union all
    select 'silver', 'maintenance', maintenance_id::text,
           date_trunc('month', nullif(maintenance_date::text, '')::timestamp)::date,
           (total_cost)::numeric, null::numeric, null::numeric, 1::bigint
    from :"silver".maintenance_records
    union all
    select 'bronze', 'safety', incident_id::text,
           date_trunc('month', nullif(incident_date::text, '')::timestamp)::date,
           (vehicle_damage_cost::numeric + cargo_damage_cost::numeric)::numeric, null::numeric, null::numeric, 1::bigint
    from bronze.mongo__safety_incidents
    union all
    select 'silver', 'safety', incident_id::text,
           date_trunc('month', nullif(incident_date::text, '')::timestamp)::date,
           (vehicle_damage_cost::numeric + cargo_damage_cost::numeric)::numeric, null::numeric, null::numeric, 1::bigint
    from :"silver".safety_incidents
    union all
    select 'bronze', 'delivery', event_id::text,
           date_trunc('month', nullif(scheduled_datetime, '')::timestamptz at time zone 'UTC')::date,
           (null)::numeric, null::numeric, null::numeric, 1::bigint
    from bronze.mongo__delivery_events
    union all
    select 'silver', 'delivery', event_id::text,
           date_trunc('month', scheduled_datetime::timestamptz at time zone 'UTC')::date,
           (null)::numeric, null::numeric, null::numeric, 1::bigint
    from :"silver".delivery_events
    union all
    select 'gold', 'load', load_id, d.month_start_date, revenue, null, null, 1
    from :"gold".fct_shipments f
    left join :"gold".dim_date d on d.date_key = f.load_date_key
    where load_id is not null
    union all
    select 'gold', 'trip', shipment_key::text, d.month_start_date,
           null, actual_distance_miles, fuel_gallons_used, 1
    from :"gold".fct_shipments f
    left join :"gold".dim_date d on d.date_key = f.dispatch_date_key
    where has_trip
    union all
    select 'gold (single-trip shipment input)', 'trip', trip_id, d.month_start_date,
           null, actual_distance_miles, fuel_gallons_used, 1
    from :"gold".fct_shipments f
    left join :"gold".dim_date d on d.date_key = f.dispatch_date_key
    where trip_id is not null
    union all
    select 'gold', lower(event_category), event_key::text, d.month_start_date,
           event_cost, null, gallons, 1
    from :"gold".fct_fleet_events f
    left join :"gold".dim_date d on d.date_key = f.event_date_key
    union all
    select 'gold', 'delivery', event_key::text, d.month_start_date, null, null, null, 1
    from :"gold".fct_delivery_events f
    left join :"gold".dim_date d on d.date_key = f.scheduled_date_key
    union all
    select 'mart_sales_daily', 'load', mart_key::text, d.month_start_date, revenue, null, null, loads_count
    from :"marts".mart_sales_daily m
    left join :"gold".dim_date d on d.date_key = m.load_date_key
    union all
    select 'mart_customer_service_monthly', v.subject, m.mart_key::text, m.month_start_date,
           v.money, v.miles, null, v.record_count
    from :"marts".mart_customer_service_monthly m
    cross join lateral (values
        ('load', m.revenue, null::bigint, m.loads_count),
        ('trip', null, m.distance_miles, m.trips_count),
        ('delivery', null, null, m.delivery_events_count)
    ) as v(subject, money, miles, record_count)
    where v.record_count > 0
    union all
    select 'mart_driver_scorecard_monthly', v.subject, m.mart_key::text, m.month_start_date,
           v.money, v.miles, v.gallons, v.record_count
    from :"marts".mart_driver_scorecard_monthly m
    cross join lateral (values
        ('trip', null::numeric, m.distance_miles, m.trip_fuel_gallons, m.trips_count),
        ('delivery', null, null, null, m.delivery_events_count),
        ('fuel', m.fuel_cost, null, m.fuel_gallons_purchased, m.fuel_purchases_count),
        ('safety', m.damage_cost, null, null, m.incidents_count)
    ) as v(subject, money, miles, gallons, record_count)
    where v.record_count > 0
    union all
    select 'mart_equipment_utilization_daily', 'trip', mart_key::text, d.month_start_date,
           null, distance_miles, fuel_gallons_used, trips_count
    from :"marts".mart_equipment_utilization_daily m
    left join :"gold".dim_date d on d.date_key = m.dispatch_date_key
    union all
    select 'mart_truck_cost_monthly', v.subject, m.mart_key::text, m.month_start_date,
           v.money, v.miles, v.gallons, v.record_count
    from :"marts".mart_truck_cost_monthly m
    cross join lateral (values
        ('trip', null::numeric, m.distance_miles, m.mpg_gallons, m.trips_count),
        ('fuel', m.fuel_cost, null, m.fuel_gallons, m.fuel_purchases_count),
        ('maintenance', m.maintenance_cost, null, null, m.maintenance_orders),
        ('safety', m.damage_cost, null, null, m.incidents_count)
    ) as v(subject, money, miles, gallons, record_count)
    where v.record_count > 0
    union all
    select 'mart_delivery_performance_daily', 'delivery', mart_key::text, d.month_start_date,
           null, null, null, events_count
    from :"marts".mart_delivery_performance_daily m
    left join :"gold".dim_date d on d.date_key = m.scheduled_date_key
)
select subject, case when grouping(month) = 1 then 'all' else coalesce(month::text, 'unknown') end as period,
       layer, count(*) as physical_rows, count(distinct record_key) as distinct_keys,
       sum(logical_rows) as logical_rows, sum(money) as money, sum(miles) as miles, sum(gallons) as gallons
from measures
group by grouping sets ((subject, layer, month), (subject, layer))
order by subject, grouping(month) desc, month nulls last, layer;

rollback;
