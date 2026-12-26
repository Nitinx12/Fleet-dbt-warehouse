{# Synchronize incremental target membership after a committed source deletion. #}
{% macro lock_source_deletions() -%}
    {% if is_incremental() %}
        select pg_advisory_xact_lock_shared(hashtextextended('fleet_source_deletions', 0))
    {% endif %}
{%- endmacro %}

{% macro source_deletion_pending() -%}
    {%- set build_column = config.require('meta')['deletion_build_timestamp'] -%}
    coalesce(
        (select deleted_at from {{ source('ingestion_audit', 'v_latest_source_deletion') }}) >
        (select coalesce(max({{ build_column }}), '-infinity'::timestamptz) from {{ this }}),
        false
    )
{%- endmacro %}

{% macro get_incremental_reconcile_deletes_sql(args) -%}
    delete from {{ args['target_relation'] }} as existing
    where {{ source_deletion_pending() }}
      and not exists (
          select 1 from {{ args['temp_relation'] }} as incoming
          where incoming.{{ args['unique_key'] }} = existing.{{ args['unique_key'] }}
      );

    {{ get_incremental_delete_insert_sql(args) }}
{%- endmacro %}

{% macro preserve_active_reference(reference, parent, key) -%}
    case when exists (
        select 1 from {{ source('ingestion_audit', 'source_key_deletions') }} as removed
        where removed.landing_table = '{{ parent }}'
          and removed.business_key = jsonb_build_object('{{ key }}', {{ reference }})
    ) and not exists (
        select 1 from {{ source('bronze', parent) }} as active
        where active.{{ key }} = {{ reference }}
    ) then null else {{ reference }} end
{%- endmacro %}
