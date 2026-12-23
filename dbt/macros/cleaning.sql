{% macro clean_string(column) -%}
    nullif(trim({{ column }}), '')
{%- endmacro %}

{% macro clean_date(column) -%}
    case
        when {{ column }} is null or trim({{ column }}::text) = '' then null
        else {{ column }}::date
    end
{%- endmacro %}

{% macro clean_timestamp(column) -%}
    case
        when {{ column }} is null or trim({{ column }}::text) = '' then null
        else {{ column }}::timestamp
    end
{%- endmacro %}

{% macro clean_utc_timestamp(column) -%}
    case
        when nullif(trim({{ column }}::text), '') is null then null
        when trim({{ column }}::text) ~* '[T ].*(Z|[+-][0-9]{2}(:?[0-9]{2})?)$'
            then {{ column }}::timestamptz at time zone 'UTC'
        else {{ column }}::timestamp
    end
{%- endmacro %}

