-- Fingerprint stable row payloads and keep warehouse load timestamps out of the comparison.
\set ON_ERROR_STOP on
begin isolation level repeatable read read only;
set local timezone = 'UTC';
set local statement_timeout = '120s';

select string_agg(format(
    'select %L, count(*), md5(string_agg(row_digest, '''' order by row_digest)) '
    'from (select md5((to_jsonb(t) - %L::text[])::text) as row_digest from %I.%I t) rows',
    n.nspname || '.' || c.relname,
    case when n.nspname = 'bronze' then '{}' else
        '{bronze_ingested_at,silver_loaded_at,gold_loaded_at,source_loaded_at,source_gold_loaded_at,mart_loaded_at,reconciled_at}'
    end,
    n.nspname, c.relname
), ' union all ' order by n.nspname, c.relname)
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname in ('bronze', :'silver', :'gold', :'marts')
  and c.relkind in ('r', 'p')
  and (n.nspname <> 'bronze' or c.relname like 'mysql\_\_%' or c.relname like 'mongo\_\_%')
\gexec

rollback;
