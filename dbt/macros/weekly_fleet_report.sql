-- Summarize sales and deliveries within a completed reporting week.
{% macro weekly_fleet_report(week_start, week_end) %}
    {% set week_start = modules.datetime.date.fromisoformat(week_start) %}
    {% set week_end = modules.datetime.date.fromisoformat(week_end) %}
    {% set report_sql %}
        with sales as (
            select
                count(*) > 0 as has_sales,
                coalesce(sum(loads_count), 0) as loads,
                coalesce(sum(revenue), 0) as revenue
            from {{ ref('mart_sales_daily') }}
            where load_date >= date '{{ week_start }}'
                and load_date < date '{{ week_end }}'
        ), deliveries as (
            select
                count(*) > 0 as has_deliveries,
                coalesce(sum(completed_events), 0) as completed_deliveries,
                round(100.0 * sum(on_time_events) / nullif(sum(on_time_known_events), 0), 2) as on_time_pct
            from {{ ref('mart_delivery_performance_daily') }}
            where scheduled_date >= date '{{ week_start }}'
                and scheduled_date < date '{{ week_end }}'
                and event_type = 'DELIVERY'
        )
        select
            sales.has_sales or deliveries.has_deliveries as has_data,
            sales.loads,
            sales.revenue,
            deliveries.completed_deliveries,
            deliveries.on_time_pct
        from sales
        cross join deliveries
    {% endset %}
    {% set report = run_query(report_sql).rows[0] %}
    {% set last_date = week_end - modules.datetime.timedelta(days=1) %}
    {% set title = 'Fleet weekly report ' ~ week_start ~ ' to ' ~ last_date %}
    {% if report['has_data'] %}
        {% set rate = report['on_time_pct'] %}
        {% set on_time = (rate ~ '%') if rate is not none else 'N/A' %}
        {% do log(title ~ ' | Loads ' ~ report['loads'] ~ ' | Revenue ' ~ report['revenue']
            ~ ' | Completed deliveries ' ~ report['completed_deliveries']
            ~ ' | On-time delivery rate ' ~ on_time, info=true) %}
    {% else %}
        {% do log(title ~ ' | No data for this week', info=true) %}
    {% endif %}
{% endmacro %}
