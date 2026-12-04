-- ============================================================
-- Script Name : 09_lp_check_domain_values.sql
-- Purpose     : Validate that gold columns hold only values
--               inside their declared domain. Fails with a single
--               error that lists all violations.
-- Config      : v_domains, one rule per column, mirroring the
--               accepted_values in dbt/models/gold/schema.yml:
--                 {"table","col","values":[...]}  enum domain
--                 {"table","col","min":n}         numeric floor
--                 {"table","col","max":n}         numeric ceiling
-- Checks      : 1. Table and column exist
--               2. Rule declares values, min and/or max
--               3. Enum: every non-NULL value is in the list
--                  (btrim applied, case-sensitive)
--               4. Numeric: every non-NULL value parses as a
--                  number and lies within min..max (inclusive)
-- Behavior    : NULL values are ignored; all violations are
--               collected before raising; missing tables or
--               columns are reported and skipped.
-- Scope       : numeric bounds live in 06_lp_check_numeric_ranges
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema         CONSTANT TEXT := 'gold';
    v_example_limit  CONSTANT INT  := 5;     -- max distinct bad values shown per rule

    -- one entry per constrained column
    v_domains        CONSTANT JSONB := '[
        {"table": "dim_customers",    "col": "customer_type",       "values": ["Spot", "Contract", "Dedicated", "Unknown"]},
        {"table": "dim_customers",    "col": "credit_terms_band",   "values": ["15-30 days", "31-45 days", "46-60 days", "Unknown"]},
        {"table": "dim_customers",    "col": "primary_freight_type","values": ["Automotive", "Consumer Goods", "Electronics", "Food/Beverage", "General", "Retail", "Unknown"]},
        {"table": "dim_customers",    "col": "account_status",      "values": ["Active", "Inactive", "Unknown"]},

        {"table": "dim_drivers",      "col": "age_band",            "values": ["18-24", "25-34", "35-44", "45-54", "55-64", "65+", "Unknown"]},
        {"table": "dim_drivers",      "col": "employment_status",   "values": ["Active", "Inactive", "Terminated", "On Leave", "Unknown"]},
        {"table": "dim_drivers",      "col": "cdl_class",           "values": ["A", "B", "C", "Unknown"]},
        {"table": "dim_drivers",      "col": "experience_band",     "values": ["<1 year", "1-4 years", "5-9 years", "10-19 years", "20+ years", "Unknown"]},
        {"table": "dim_drivers",      "col": "tenure_band",         "values": ["<1 year", "1-2 years", "3-5 years", "6-10 years", "10+ years", "Unknown"]},

        {"table": "dim_equipment",    "col": "equipment_type",      "values": ["Truck", "Trailer", "Unknown"]},
        {"table": "dim_equipment",    "col": "trailer_type",        "values": ["Dry Van", "Refrigerated", "N/A", "Unknown"]},
        {"table": "dim_equipment",    "col": "status",              "values": ["Active", "Maintenance", "Inactive", "Unknown"]},
        {"table": "dim_equipment",    "col": "age_band",            "values": ["0-2 years", "3-5 years", "6-10 years", "11+ years", "Unknown"]},
        {"table": "dim_equipment",    "col": "fuel_type",           "values": ["Diesel", "N/A", "Unknown"]},

        {"table": "dim_facilities",   "col": "facility_type",       "values": ["Cross-Dock", "Distribution Center", "Terminal", "Warehouse", "Unknown"]},

        {"table": "dim_routes",       "col": "haul_type",           "values": ["Short Haul", "Medium Haul", "Long Haul", "Unknown"]},

        {"table": "fct_shipments",    "col": "load_type",           "values": ["Dry Van", "Refrigerated", "Flatbed", "Tanker", "Unknown"]},
        {"table": "fct_shipments",    "col": "load_status",         "values": ["Completed", "In Transit", "Delivered", "Cancelled", "Booked", "Unknown"]},
        {"table": "fct_shipments",    "col": "booking_type",        "values": ["Dedicated", "Contract", "Spot", "Unknown"]},
        {"table": "fct_shipments",    "col": "trip_status",         "values": ["Completed", "In Transit", "Planned", "Cancelled", "Unknown"]},

        {"table": "fct_delivery_events", "col": "event_type",       "values": ["DELIVERY", "PICKUP", "Unknown"]},

        {"table": "fct_fleet_events", "col": "event_category",      "values": ["Fuel", "Maintenance", "Safety"]},
        {"table": "fct_fleet_events", "col": "event_type",          "values": ["Fuel Purchase", "Brake", "Engine", "Inspection", "Preventive", "Repair", "Tire", "Transmission", "Accident", "Customer Complaint", "Dot Violation", "Equipment Damage", "Moving Violation", "Unknown"]}
    ]'::JSONB;

    v_num_regex      CONSTANT TEXT := '^-?[0-9]{1,18}([.][0-9]{1,6})?$';

    -- ---------- working variables ----------
    rel             RECORD;
    v_table         TEXT;
    v_col           TEXT;
    v_label         TEXT;
    v_rel           TEXT;
    v_oid           REGCLASS;
    v_missing       TEXT[];
    v_vals_txt      TEXT;
    v_arr           TEXT;
    v_parts         TEXT[];
    v_pred          TEXT;
    v_bound         TEXT;
    v_sql           TEXT;
    v_res           JSONB;
    v_n             BIGINT;
    v_checked       INT    := 0;
    v_skipped       INT    := 0;
    v_violations    TEXT[] := ARRAY[]::TEXT[];
BEGIN
    -- ======================================================
    -- DQ loop: one iteration per configured domain rule
    -- ======================================================
    FOR rel IN
        SELECT x.ord, x.j
        FROM   jsonb_array_elements(v_domains) WITH ORDINALITY AS x(j, ord)
        ORDER  BY x.ord
    LOOP
        v_table := rel.j ->> 'table';
        v_col   := rel.j ->> 'col';
        v_label := format('%s.%s.%s', v_schema, v_table, v_col);
        v_rel   := format('%I.%I', v_schema, v_table);

        -- ---- check 1: table and column exist ----
        v_oid := to_regclass(v_rel);
        v_missing := ARRAY[]::TEXT[];

        IF v_oid IS NULL THEN
            v_violations := v_violations || format('%s: table %s not found (skipped)', v_label, v_rel);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        IF NOT EXISTS (
            SELECT 1
            FROM   pg_attribute a
            WHERE  a.attrelid = v_oid::OID
              AND  a.attname  = v_col
              AND  a.attnum   > 0
              AND  NOT a.attisdropped
        ) THEN
            v_violations := v_violations || format('%s: column %s.%s not found (skipped)', v_label, v_rel, v_col);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        -- ---- check 2: rule declares a domain ----
        IF rel.j ? 'values' THEN
            SELECT string_agg(quote_literal(v), ', ' ORDER BY v)
            INTO   v_vals_txt
            FROM   jsonb_array_elements_text(rel.j -> 'values') AS t(v);

            IF v_vals_txt IS NULL THEN
                v_violations := v_violations || format('%s: empty values list (skipped)', v_label);
                v_skipped := v_skipped + 1;
                CONTINUE;
            END IF;

            v_arr := format('ARRAY[%s]', v_vals_txt);
            v_sql := format($q$
                WITH s AS MATERIALIZED (
                    SELECT btrim(ch.%1$I::text) AS v
                    FROM   %2$s ch
                    WHERE  ch.%1$I IS NOT NULL
                )
                SELECT to_jsonb(q) FROM (
                    SELECT (SELECT count(*) FROM s WHERE NOT (v = ANY(%3$s))) AS n_bad,
                           (SELECT string_agg(quote_literal(v), ', ' ORDER BY v)
                              FROM (SELECT DISTINCT v FROM s
                                    WHERE NOT (v = ANY(%3$s))
                                    ORDER BY v LIMIT %4$s) t) AS examples
                ) q
            $q$, v_col, v_rel, v_arr, v_example_limit);

            EXECUTE v_sql INTO v_res;

            v_checked := v_checked + 1;
            v_n := (v_res ->> 'n_bad')::BIGINT;
            IF v_n > 0 THEN
                v_violations := v_violations || format(
                    '%s: %s value(s) outside accepted domain, e.g. %s',
                    v_label, v_n, COALESCE(v_res ->> 'examples', '?'));
            END IF;
            CONTINUE;
        END IF;

        v_parts := ARRAY[]::TEXT[];
        IF rel.j ? 'min' THEN
            v_parts := v_parts || format('n < %s', (rel.j ->> 'min')::NUMERIC);
        END IF;
        IF rel.j ? 'max' THEN
            v_parts := v_parts || format('n > %s', (rel.j ->> 'max')::NUMERIC);
        END IF;

        IF array_length(v_parts, 1) IS NULL THEN
            v_violations := v_violations || format('%s: rule declares no values, min or max (skipped)', v_label);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        v_pred  := array_to_string(v_parts, ' OR ');
        v_bound := concat_ws(', ',
                     CASE WHEN rel.j ? 'min' THEN 'min=' || (rel.j ->> 'min') END,
                     CASE WHEN rel.j ? 'max' THEN 'max=' || (rel.j ->> 'max') END);

        -- ---- checks 3 + 4: numeric parse and range, one scan ----
        v_sql := format($q$
            WITH s AS MATERIALIZED (
                SELECT btrim(ch.%1$I::text) AS v
                FROM   %2$s ch
                WHERE  ch.%1$I IS NOT NULL
            ), p AS (
                SELECT v,
                       (v ~ %3$L) AS is_num,
                       CASE WHEN v ~ %3$L THEN v::NUMERIC END AS n
                FROM   s
            )
            SELECT to_jsonb(q) FROM (
                SELECT (SELECT count(*) FROM p WHERE NOT is_num) AS n_nonnum,
                       (SELECT count(*) FROM p WHERE is_num AND (%4$s)) AS n_range,
                       (SELECT string_agg(quote_literal(v), ', ' ORDER BY v)
                          FROM (SELECT DISTINCT v FROM p WHERE NOT is_num
                                ORDER BY v LIMIT %5$s) t) AS ex_nonnum,
                       (SELECT string_agg(quote_literal(v), ', ' ORDER BY v)
                          FROM (SELECT DISTINCT v FROM p WHERE is_num AND (%4$s)
                                ORDER BY v LIMIT %5$s) t) AS ex_range
            ) q
        $q$, v_col, v_rel, v_num_regex, v_pred, v_example_limit);

        EXECUTE v_sql INTO v_res;

        v_checked := v_checked + 1;

        v_n := (v_res ->> 'n_nonnum')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s non-numeric value(s) in numeric domain (%s), e.g. %s',
                v_label, v_n, v_bound, COALESCE(v_res ->> 'ex_nonnum', '?'));
        END IF;

        v_n := (v_res ->> 'n_range')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s value(s) outside numeric domain (%s), e.g. %s',
                v_label, v_n, v_bound, COALESCE(v_res ->> 'ex_range', '?'));
        END IF;
    END LOOP;

    -- ======================================================
    -- Verdict
    -- ======================================================
    IF array_length(v_violations, 1) > 0 THEN
        RAISE EXCEPTION E'FOUND BAD DATA: schema "%", % violation(s); % rule(s) checked, % skipped\nChecked: schema=%, checked=%, skipped=%\nViolations:\n  - %',
            v_schema,
            array_length(v_violations, 1),
            v_checked,
            v_skipped,
            v_schema,
            v_checked,
            v_skipped,
            array_to_string(v_violations, E'\n  - ');
    END IF;

    RAISE NOTICE 'Domain value check passed: % rule(s) checked in schema "%"',
        v_checked, v_schema;
END
$$;
