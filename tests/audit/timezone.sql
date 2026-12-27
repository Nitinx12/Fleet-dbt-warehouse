-- Verify that an offset timestamp crossing local midnight falls in the UTC month.
\set ON_ERROR_STOP on
begin isolation level repeatable read read only;
set local timezone = 'Asia/Kolkata';

select count(*) as boundary_rows,
       count(*) filter (
           where s.scheduled_datetime = timestamp '2022-01-31 22:05:00'
             and g.scheduled_date_key = 20220131
       ) as correctly_grouped
from :"silver".delivery_events s
join :"gold".fct_delivery_events g on g.event_id = s.event_id
where s.event_id = :'edge_id';

rollback;
