-- Aggregate comparable transactional measures from the MySQL source.
with tx as (
    select 'load' as subject, load_id as business_key, date_format(load_date, '%Y-%m-01') as period,
           cast(revenue as decimal(12, 2)) as money, null as miles, null as gallons
    from loads
    union all
    select 'trip', trip_id, date_format(dispatch_date, '%Y-%m-01'),
           null, actual_distance_miles, cast(fuel_gallons_used as decimal(10, 4))
    from trips
    union all
    select 'fuel', fuel_purchase_id, date_format(purchase_date, '%Y-%m-01'),
           cast(total_cost as decimal(10, 4)), null, cast(gallons as decimal(10, 4))
    from fuel_purchases
)
select subject, case when grouping(period) = 1 then 'all' else coalesce(period, 'unknown') end,
       count(*), count(distinct business_key), sum(money), sum(miles), sum(gallons)
from tx
group by subject, period with rollup
having grouping(subject) = 0;
