-- Compare stream lifecycle rows and scheduled UTC delivery totals with the batch fact.
\set ON_ERROR_STOP on
begin isolation level repeatable read read only;
set local timezone = 'UTC';

select count(*) as raw_rows, count(distinct (event_id, event_type)) as lifecycle_keys,
       count(distinct event_id) as delivery_keys
from realtime.delivery_events_raw;

select stage, count(*) as observations
from audit.stream_delivery_evidence
group by stage
order by stage;

with arrivals as (
    select event_id, scheduled_date as day from realtime.delivery_arrivals
), batch as (
    select f.event_id, d.date_day as day
    from :"gold".fct_delivery_events f
    left join :"gold".dim_date d on d.date_key = f.scheduled_date_key
    where lower(f.event_type) = 'delivery' and f.actual_datetime is not null
)
select case when grouping(coalesce(a.day, b.day)) = 1 then 'all'
            else coalesce(coalesce(a.day, b.day)::text, 'unknown') end as period,
       count(a.event_id) as stream_deliveries, count(b.event_id) as batch_deliveries,
       count(*) filter (where b.event_id is null) as stream_only,
       count(*) filter (where a.event_id is null) as batch_only
from arrivals a full join batch b on b.event_id = a.event_id and b.day is not distinct from a.day
group by grouping sets ((coalesce(a.day, b.day)), ())
order by grouping(coalesce(a.day, b.day)) desc, coalesce(a.day, b.day);

select lower(event_type) as stop_type, count(*) as batch_events
from :"gold".fct_delivery_events
group by lower(event_type)
order by stop_type;

rollback;
