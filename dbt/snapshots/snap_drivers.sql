-- Non-PII driver attribute history for SCD2 analysis.
{% snapshot snap_drivers %}
{{ config(
    target_schema = 'snapshots',
    unique_key = 'driver_id',
    strategy = 'check',
    check_cols = [
        'hire_date',
        'termination_date',
        'license_state',
        'home_terminal',
        'employment_status',
        'cdl_class',
        'years_experience'
    ]
) }}

SELECT
    driver_id,
    hire_date,
    termination_date,
    license_state,
    home_terminal,
    employment_status,
    cdl_class,
    years_experience,
    is_active,
    is_employment_consistent,
    tenure_years,
    age_band,
    silver_loaded_at
FROM {{ ref('drivers') }}

{% endsnapshot %}
