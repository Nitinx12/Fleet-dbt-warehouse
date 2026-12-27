-- Count orphaned contract references and delivery join fan-out.
\set ON_ERROR_STOP on
begin isolation level repeatable read read only;
set local statement_timeout = '120s';

with refs(source_system, child, foreign_key, parent, primary_key) as (
    values
    ('mongo', 'maintenance_records', 'truck_id', 'trucks', 'truck_id'),
    ('mongo', 'delivery_events', 'load_id', 'loads', 'load_id'),
    ('mongo', 'delivery_events', 'trip_id', 'trips', 'trip_id'),
    ('mongo', 'delivery_events', 'facility_id', 'facilities', 'facility_id'),
    ('mysql', 'fuel_purchases', 'trip_id', 'trips', 'trip_id'),
    ('mysql', 'fuel_purchases', 'truck_id', 'trucks', 'truck_id'),
    ('mysql', 'fuel_purchases', 'driver_id', 'drivers', 'driver_id'),
    ('mysql', 'loads', 'customer_id', 'customers', 'customer_id'),
    ('mysql', 'loads', 'route_id', 'routes', 'route_id'),
    ('mysql', 'trips', 'load_id', 'loads', 'load_id'),
    ('mysql', 'trips', 'driver_id', 'drivers', 'driver_id'),
    ('mysql', 'trips', 'truck_id', 'trucks', 'truck_id'),
    ('mysql', 'trips', 'trailer_id', 'trailers', 'trailer_id'),
    ('mongo', 'safety_incidents', 'trip_id', 'trips', 'trip_id'),
    ('mongo', 'safety_incidents', 'truck_id', 'trucks', 'truck_id'),
    ('mongo', 'safety_incidents', 'driver_id', 'drivers', 'driver_id')
),
layers as (
    select 'bronze' as schema_name, true as bronze
    union all
    select :'silver', false
)
select string_agg(format(
    'select %L as relation, %L as foreign_key, count(*) as orphans '
    'from %I.%I c where c.%I is not null and not exists '
    '(select 1 from %I.%I p where p.%I = c.%I)',
    schema_name || '.' || child, foreign_key, schema_name,
    case when bronze then source_system || '__' || child else child end,
    foreign_key, schema_name, case when bronze then 'mysql__' || parent else parent end,
    primary_key, foreign_key
), ' union all ' order by schema_name, child, foreign_key)
from refs cross join layers
\gexec

select
    (select count(*) from :"silver".delivery_events) as silver_events,
    count(*) as joined_event_rows,
    count(distinct e.event_id) as distinct_joined_events
from :"silver".delivery_events e
left join :"silver".trips t on t.trip_id = e.trip_id
left join :"silver".loads l on l.load_id = e.load_id;

select count(*) filter (where trips > 1) as multi_trip_shipments,
       count(*) filter (where first_month <> last_month) as multi_month_shipments
from (
    select coalesce(load_id, trip_id) as shipment, count(*) as trips,
           min(date_trunc('month', dispatch_date)) as first_month,
           max(date_trunc('month', dispatch_date)) as last_month
    from :"silver".trips
    group by coalesce(load_id, trip_id)
) as shipments;

rollback;
