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

select count(*) filter (where to_jsonb(s) ? 'license_number') as silver_rows_with_raw_license_column,
       count(*) filter (where to_jsonb(s) ? 'date_of_birth') as silver_rows_with_birth_date_column,
       count(*) filter (where to_jsonb(s)->>'license_number_hash' ~ '^[0-9a-f]{64}$') as silver_hashes,
       count(*) filter (where g.license_number_hash ~ '^[0-9a-f]{64}$') as gold_hashes,
       count(*) filter (where g.license_number_hash = nullif(regexp_replace(upper(trim(b.license_number)), '[^A-Z0-9]', '', 'g'), '')) as raw_license_matches,
       count(*) filter (where g.license_number_hash is distinct from to_jsonb(s)->>'license_number_hash') as mismatched_hashes,
       count(*) filter (where g.age_band is not null) as gold_age_bands,
       count(*) filter (where g.age_band is distinct from to_jsonb(s)->>'age_band') as mismatched_age_bands
from :"silver".drivers s
join bronze.mysql__drivers b using (driver_id)
left join :"gold".dim_drivers g using (driver_id);

with source_cards as (
    select fuel_purchase_id, nullif(trim(fuel_card_number), '') as card
    from bronze.mysql__fuel_purchases
), masks as (
    select fuel_purchase_id, case
        when length(card) <= 4 then repeat('*', length(card))
        else repeat('*', length(card) - 4) || right(card, 4)
    end as expected
    from source_cards
)
select count(*) filter (where to_jsonb(s) ? 'fuel_card_number') as silver_rows_with_raw_card_column,
       count(*) filter (where to_jsonb(s)->>'fuel_card_masked' is not null) as silver_masked_cards,
       count(*) filter (where g.fuel_card_masked is not null) as gold_masked_cards,
       count(*) filter (where to_jsonb(s)->>'fuel_card_masked' is distinct from m.expected) as incorrect_silver_masks,
       count(*) filter (where g.fuel_card_masked is distinct from m.expected) as incorrect_gold_masks
from :"silver".fuel_purchases s
join masks m using (fuel_purchase_id)
left join :"gold".fct_fleet_events g on g.source_record_id = s.fuel_purchase_id and g.event_category = 'Fuel';

select count(*) as safety_events,
       count(*) filter (where service_description is not null) as described_safety_events
from :"gold".fct_fleet_events
where event_category = 'Safety';

rollback;
