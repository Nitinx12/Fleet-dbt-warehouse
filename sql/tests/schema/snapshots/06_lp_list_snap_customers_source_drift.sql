-- ============================================================
-- Script Name : 06_lp_list_snap_customers_source_drift.sql
-- Purpose     : List snapshot source drift in snapshots.snap_customers
--               vs silver.customers: keys and checked attributes.
-- Output      : customer_id, drift_type, changed_columns.
-- Checks      : 1. missing_in_snapshot: key in silver, no current snapshot version
--               2. missing_in_source: current snapshot version, key not in silver
--               3. attribute_drift: checked attribute differs between silver and snapshot
-- Note        : checked attributes = dbt check_cols: customer_name, customer_type,
--               credit_terms_days, primary_freight_type, account_status,
--               contract_start_date, annual_revenue_potential
--               (see dbt/snapshots/snap_customers.sql).
-- ============================================================

WITH current_snapshot AS (
    SELECT * FROM snapshots.snap_customers WHERE dbt_valid_to IS NULL
),
drift AS (
    SELECT
        s.customer_id,
        'missing_in_snapshot'::TEXT AS drift_type,
        ARRAY[]::TEXT[] AS changed_columns
    FROM silver.customers s
    LEFT JOIN current_snapshot c ON c.customer_id = s.customer_id
    WHERE c.customer_id IS NULL

    UNION ALL

    SELECT
        c.customer_id,
        'missing_in_source',
        ARRAY[]::TEXT[]
    FROM current_snapshot c
    LEFT JOIN silver.customers s ON s.customer_id = c.customer_id
    WHERE s.customer_id IS NULL

    UNION ALL

    SELECT
        s.customer_id,
        'attribute_drift',
        ARRAY_REMOVE(
            ARRAY[
                CASE WHEN s.customer_name IS DISTINCT FROM c.customer_name THEN 'customer_name' END,
                CASE WHEN s.customer_type IS DISTINCT FROM c.customer_type THEN 'customer_type' END,
                CASE WHEN s.credit_terms_days IS DISTINCT FROM c.credit_terms_days THEN 'credit_terms_days' END,
                CASE WHEN s.primary_freight_type IS DISTINCT FROM c.primary_freight_type THEN 'primary_freight_type' END,
                CASE WHEN s.account_status IS DISTINCT FROM c.account_status THEN 'account_status' END,
                CASE WHEN s.contract_start_date IS DISTINCT FROM c.contract_start_date THEN 'contract_start_date' END,
                CASE WHEN s.annual_revenue_potential IS DISTINCT FROM c.annual_revenue_potential THEN 'annual_revenue_potential' END
            ],
            NULL
        )
    FROM silver.customers s
    JOIN current_snapshot c ON c.customer_id = s.customer_id
    WHERE s.customer_name IS DISTINCT FROM c.customer_name
       OR s.customer_type IS DISTINCT FROM c.customer_type
       OR s.credit_terms_days IS DISTINCT FROM c.credit_terms_days
       OR s.primary_freight_type IS DISTINCT FROM c.primary_freight_type
       OR s.account_status IS DISTINCT FROM c.account_status
       OR s.contract_start_date IS DISTINCT FROM c.contract_start_date
       OR s.annual_revenue_potential IS DISTINCT FROM c.annual_revenue_potential
)
SELECT customer_id, drift_type, changed_columns
FROM drift
ORDER BY drift_type, customer_id;
