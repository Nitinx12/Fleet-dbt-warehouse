{#
    Helper macros for the gold marts.

    mart_watermark   high-water mark of the fact layer already folded into THIS mart.
                     Compared against fact.gold_loaded_at (not silver_loaded_at), because marts read
                     gold facts, and gold_loaded_at is refreshed whenever a fact row is rebuilt.
    mart_key         surrogate key over the mart grain (single column, so delete+insert has one unique_key).
    mart_hash        fingerprint of the denormalised dimension attributes stored on a mart row. Used to
                     detect SCD1 overwrites in a dimension and re-compute only the affected mart rows.
    mart_ratio       safe division: ratio of sums, NULL when the denominator is 0 / NULL.
    mart_month_key   YYYYMM integer from a dim_date row; -1 when the fact points at the Unknown date.
#}

{% macro mart_watermark(column='source_gold_loaded_at') -%}
    (case when {{ source_deletion_pending() }} then '-infinity'::timestamptz
        else (select coalesce(max({{ column }}), '1900-01-01'::timestamptz) from {{ this }}) end)
{%- endmacro %}


{% macro mart_key(exprs) -%}
    MD5(CONCAT_WS('|'{% for e in exprs %}, ({{ e }})::TEXT{% endfor %}))
{%- endmacro %}


{% macro mart_hash(exprs) -%}
    MD5(CONCAT_WS('|'{% for e in exprs %}, COALESCE(({{ e }})::TEXT, '~'){% endfor %}))
{%- endmacro %}


{% macro mart_ratio(num, den, digits=4) -%}
    ROUND(({{ num }})::NUMERIC / NULLIF(({{ den }})::NUMERIC, 0), {{ digits }})
{%- endmacro %}


{% macro mart_month_key(alias) -%}
    COALESCE({{ alias }}.year_number * 100 + {{ alias }}.month_number, -1)
{%- endmacro %}

{% macro equipment_trip_rows() -%}
    select
        {{ gold_date_key('trip.dispatch_date') }} as dispatch_date_key,
        {{ gold_dimension_key('trip.truck_id', 'dim_equipment', 'equipment_key', 'Truck') }} as truck_key,
        {{ gold_dimension_key('trip.trailer_id', 'dim_equipment', 'equipment_key', 'Trailer') }} as trailer_key,
        trip.actual_distance_miles,
        trip.actual_duration_hours,
        trip.fuel_gallons_used,
        trip.idle_time_hours,
        trip.is_mpg_consistent,
        trip.silver_loaded_at as trip_loaded_at
    from {{ ref('trips') }} as trip
{%- endmacro %}

{% macro get_incremental_reconcile_mart_groups_sql(args) -%}
    {%- set columns = args['dest_columns'] -%}
    {%- set key = adapter.quote(args['unique_key']) -%}
    {%- set measures = columns | rejectattr('name', 'in', ['mart_loaded_at', 'source_gold_loaded_at']) | list -%}
    delete from {{ args['target_relation'] }} as previous
    where not exists (
        select 1 from {{ args['temp_relation'] }} as current_groups
        where current_groups.{{ key }} = previous.{{ key }}
    );

    insert into {{ args['target_relation'] }} as previous ({{ get_quoted_csv(columns | map(attribute='name')) }})
    select {{ get_quoted_csv(columns | map(attribute='name')) }} from {{ args['temp_relation'] }}
    on conflict ({{ key }}) do update set
        {% for column in columns if column.name != args['unique_key'] -%}
            {{ column.quoted }} = excluded.{{ column.quoted }}{{ ',' if not loop.last }}
        {% endfor %}
    where row({% for column in measures %}previous.{{ column.quoted }}{{ ', ' if not loop.last }}{% endfor %})
        is distinct from row({% for column in measures %}excluded.{{ column.quoted }}{{ ', ' if not loop.last }}{% endfor %});
{%- endmacro %}
