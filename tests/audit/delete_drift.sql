-- Explain bronze-to-silver delete drift without exposing business keys.
\set ON_ERROR_STOP on
begin isolation level repeatable read read only;
set local statement_timeout = '120s';

select 'customers' as relation,
       count(*) filter (where b.customer_id is null) as silver_only,
       count(*) filter (where s.customer_id is null) as bronze_only
from bronze.mysql__customers b
full join :"silver".customers s using (customer_id)
union all
select 'maintenance_records',
       count(*) filter (where b.maintenance_id is null),
       count(*) filter (where s.maintenance_id is null)
from bronze.mongo__maintenance_records b
full join :"silver".maintenance_records s using (maintenance_id);

rollback;
