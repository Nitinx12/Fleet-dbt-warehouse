-- Count rows, distinct keys, duplicate rows and null keys at each warehouse grain.
\set ON_ERROR_STOP on
begin isolation level repeatable read read only;
set local statement_timeout = '120s';
\echo relation,rows,distinct_keys,duplicate_rows,null_keys

select string_agg(format(
    'select %L, count(*), count(distinct %I), count(%I) - count(distinct %I), '
    'count(*) - count(%I) from %I.%I',
    schema_name || '.' || table_name, key_column, key_column, key_column, key_column,
    schema_name, table_name
), ' union all ' order by schema_name, table_name)
from (values
    ('bronze', 'mysql__customers', 'customer_id'),
    (:'silver', 'customers', 'customer_id'),
    ('bronze', 'mysql__drivers', 'driver_id'),
    (:'silver', 'drivers', 'driver_id'),
    ('bronze', 'mysql__facilities', 'facility_id'),
    (:'silver', 'facilities', 'facility_id'),
    ('bronze', 'mysql__fuel_purchases', 'fuel_purchase_id'),
    (:'silver', 'fuel_purchases', 'fuel_purchase_id'),
    ('bronze', 'mysql__loads', 'load_id'),
    (:'silver', 'loads', 'load_id'),
    ('bronze', 'mysql__routes', 'route_id'),
    (:'silver', 'routes', 'route_id'),
    ('bronze', 'mysql__trailers', 'trailer_id'),
    (:'silver', 'trailers', 'trailer_id'),
    ('bronze', 'mysql__trips', 'trip_id'),
    (:'silver', 'trips', 'trip_id'),
    ('bronze', 'mysql__trucks', 'truck_id'),
    (:'silver', 'trucks', 'truck_id'),
    ('bronze', 'mongo__delivery_events', 'event_id'),
    (:'silver', 'delivery_events', 'event_id'),
    ('bronze', 'mongo__maintenance_records', 'maintenance_id'),
    (:'silver', 'maintenance_records', 'maintenance_id'),
    ('bronze', 'mongo__safety_incidents', 'incident_id'),
    (:'silver', 'safety_incidents', 'incident_id'),
    (:'gold', 'dim_customers', 'customer_key'),
    (:'gold', 'dim_date', 'date_key'),
    (:'gold', 'dim_drivers', 'driver_key'),
    (:'gold', 'dim_equipment', 'equipment_key'),
    (:'gold', 'dim_facilities', 'facility_key'),
    (:'gold', 'dim_routes', 'route_key'),
    (:'gold', 'fct_delivery_events', 'event_key'),
    (:'gold', 'fct_fleet_events', 'event_key'),
    (:'gold', 'fct_shipments', 'shipment_key'),
    (:'marts', 'mart_customer_service_monthly', 'mart_key'),
    (:'marts', 'mart_delivery_performance_daily', 'mart_key'),
    (:'marts', 'mart_driver_scorecard_monthly', 'mart_key'),
    (:'marts', 'mart_equipment_utilization_daily', 'mart_key'),
    (:'marts', 'mart_sales_daily', 'mart_key'),
    (:'marts', 'mart_truck_cost_monthly', 'mart_key')
) as relations(schema_name, table_name, key_column)
\gexec

rollback;
