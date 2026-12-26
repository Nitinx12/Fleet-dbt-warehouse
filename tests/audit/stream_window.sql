-- Verify that raw accepted probes enter only eligible service windows.
\set ON_ERROR_STOP on
begin isolation level repeatable read read only;

with probes(label, event_id) as (
    values ('late', :'late_id'), ('in_window', :'in_window_id')
)
select p.label, count(distinct (r.event_id, r.event_type)) filter (where r.event_id is not null) as raw_rows,
       count(w.window_start) as matching_windows
from probes p
left join realtime.delivery_events_raw r on r.event_id = p.event_id
left join realtime.facility_service_window w
    on w.facility_id = r.facility_id and r.event_time >= w.window_start and r.event_time < w.window_end
group by p.label
order by p.label;

rollback;
