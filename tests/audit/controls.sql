-- Summarize audit coverage, freshness, run time and masking without returning sensitive values.
\set ON_ERROR_STOP on
begin isolation level repeatable read read only;
set local statement_timeout = '120s';

select status, count(*) as batches, round(min(duration_seconds), 2) as min_seconds,
       round(avg(duration_seconds), 2) as average_seconds, round(max(duration_seconds), 2) as max_seconds
from audit.v_batch_summary
group by status
order by status;

select status, round((extract(epoch from (now() - finished_at)) / 3600)::numeric, 2) as hours_since_finish,
       duration_seconds
from control.v_batch_current;

select round((extract(epoch from (now() - max(finished_at))) / 3600)::numeric, 2) as hours_since_last_success
from control.batch
where status = 'SUCCEEDED';

select status, count(*) as reconciliation_results
from audit.reconciliation_results
group by status
order by status;

select count(*) filter (where s.license_number is not null) as silver_license_values,
       count(*) filter (where s.date_of_birth is not null) as silver_birth_dates,
       count(*) filter (where g.license_number_hash ~ '^[0-9a-f]{64}$') as gold_hashes,
       count(*) filter (where g.license_number_hash = s.license_number) as raw_license_matches,
       count(*) filter (where g.age_band is not null) as gold_age_bands
from :"silver".drivers s join :"gold".dim_drivers g using (driver_id);

select count(*) filter (where s.fuel_card_number is not null) as silver_card_values,
       count(*) filter (where g.fuel_card_masked is not null) as gold_masked_cards,
       count(*) filter (where g.fuel_card_masked is distinct from
           case when s.fuel_card_number = '' or s.fuel_card_number is null then null
                when length(s.fuel_card_number) <= 4 then repeat('*', length(s.fuel_card_number))
                else repeat('*', length(s.fuel_card_number) - 4) || right(s.fuel_card_number, 4) end
       ) as incorrect_masks
from :"silver".fuel_purchases s
join :"gold".fct_fleet_events g on g.source_record_id = s.fuel_purchase_id and g.event_category = 'Fuel';

select count(*) as safety_events,
       count(*) filter (where service_description is not null) as described_safety_events
from :"gold".fct_fleet_events
where event_category = 'Safety';

rollback;
