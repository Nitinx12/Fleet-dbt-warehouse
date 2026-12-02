-- ============================================================
-- Script Name : 09_lp_check_domain_values.sql
-- Purpose     : Validate that bronze columns hold only values
--               inside their declared domain. Fails with a single
--               error that lists all violations.
-- Config      : v_domains, one rule per column, mirroring the
--               accepted_values / min / max in contracts/sources:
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
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema         CONSTANT TEXT := 'bronze';
    v_example_limit  CONSTANT INT  := 5;     -- max distinct bad values shown per rule

    -- one entry per constrained column
    v_domains        CONSTANT JSONB := '[
        {"table": "mysql__customers",      "col": "customer_type",    "values": ["Contract", "Spot", "Dedicated"]},
        {"table": "mysql__customers",      "col": "account_status",   "values": ["Active", "Inactive"]},

        {"table": "mysql__drivers",        "col": "employment_status","values": ["Active", "Terminated"]},
        {"table": "mysql__drivers",        "col": "cdl_class",        "values": ["A", "B", "C"]},
        {"table": "mysql__drivers",        "col": "years_experience", "min": 0},

        {"table": "mysql__loads",          "col": "load_type",        "values": ["Dry Van", "Refrigerated", "Flatbed", "Tanker"]},
        {"table": "mysql__loads",          "col": "load_status",      "values": ["Completed", "In Transit", "Delivered", "Cancelled", "Booked"]},
        {"table": "mysql__loads",          "col": "booking_type",     "values": ["Dedicated", "Contract", "Spot"]},
        {"table": "mysql__loads",          "col": "weight_lbs",       "min": 0},
        {"table": "mysql__loads",          "col": "pieces",           "min": 0},
        {"table": "mysql__loads",          "col": "revenue",          "min": 0},
        {"table": "mysql__loads",          "col": "fuel_surcharge",   "min": 0},
        {"table": "mysql__loads",          "col": "accessorial_charges", "min": 0},

        {"table": "mysql__trailers",       "col": "status",           "values": ["Active", "Inactive", "Maintenance"]},

        {"table": "mysql__trips",          "col": "trip_status",      "values": ["Completed", "In Transit", "Planned", "Cancelled"]},
        {"table": "mysql__trips",          "col": "actual_distance_miles", "min": 0},
        {"table": "mysql__trips",          "col": "fuel_gallons_used","min": 0},
        {"table": "mysql__trips",          "col": "idle_time_hours",  "min": 0},

        {"table": "mysql__trucks",         "col": "status",           "values": ["Active", "Maintenance", "Inactive"]},

        {"table": "mysql__routes",         "col": "base_rate_per_mile",   "min": 0},
        {"table": "mysql__routes",         "col": "fuel_surcharge_rate",  "min": 0},

        {"table": "mysql__facilities",     "col": "dock_doors",       "min": 0},

        {"table": "mysql__fuel_purchases", "col": "gallons",          "min": 0},
        {"table": "mysql__fuel_purchases", "col": "price_per_gallon", "min": 0},
        {"table": "mysql__fuel_purchases", "col": "total_cost",       "min": 0},

        {"table": "mongo__delivery_events","col": "detention_minutes","min": 0},

        {"table": "mongo__maintenance_records", "col": "odometer_reading", "min": 0},
        {"table": "mongo__maintenance_records", "col": "labor_cost",       "min": 0},
        {"table": "mongo__maintenance_records", "col": "parts_cost",       "min": 0},
        {"table": "mongo__maintenance_records", "col": "total_cost",       "min": 0},
        {"table": "mongo__maintenance_records", "col": "downtime_hours",   "min": 0},

        {"table": "mongo__safety_incidents",    "col": "vehicle_damage_cost", "min": 0},
        {"table": "mongo__safety_incidents",    "col": "cargo_damage_cost",   "min": 0},
        {"table": "mongo__safety_incidents",    "col": "claim_amount",        "min": 0}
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
