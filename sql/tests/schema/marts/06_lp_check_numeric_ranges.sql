-- ============================================================
-- Script Name : 06_lp_check_numeric_ranges.sql
-- Purpose     : Validate numeric columns in the marts schema
--               (type and bounds). Fails with a single error that
--               lists all violations.
-- Checks      : 1. Column exists
--               2. Column is numeric, or text holding a number
--               3. Optional: money columns are not float types
--                  (AGENTS.md: never use float for money)
--               4. Text values parse as numbers
--               5. Values within [min, max]
--               6. Values strictly greater than zero when gt0
-- Rule fields : table, column                  (required)
--               min, max                       (optional bounds, inclusive)
--               gt0       : true -> value must be > 0   (default false)
--               money     : true -> column must not be float (default false)
--               nullable  : false -> NULLs are violations (default true;
--                           NULLs are governed by 10_lp_check_not_nulls)
-- Note        : bounds mirror the non_negative tests in
--               dbt/models/marts/schema_marts.yml; mart money is
--               numeric, never float/double.
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema         CONSTANT TEXT := 'marts';

    -- text -> number guard: optional sign, digits with optional fraction
    v_num_regex      CONSTANT TEXT := '^[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)$';

    v_rules          CONSTANT JSONB := '[
        {"table": "mart_sales_daily",                 "column": "loads_count",        "min": 0},
        {"table": "mart_sales_daily",                 "column": "revenue",            "min": 0, "money": true},

        {"table": "mart_equipment_utilization_daily", "column": "trips_count",        "min": 0},
        {"table": "mart_equipment_utilization_daily", "column": "distance_miles",     "min": 0},

        {"table": "mart_delivery_performance_daily",  "column": "events_count",       "min": 0},
        {"table": "mart_delivery_performance_daily",  "column": "detention_minutes",  "min": 0},

        {"table": "mart_driver_scorecard_monthly",    "column": "trips_count",        "min": 0},
        {"table": "mart_driver_scorecard_monthly",    "column": "fuel_cost",          "min": 0, "money": true},
        {"table": "mart_driver_scorecard_monthly",    "column": "incidents_count",    "min": 0},

        {"table": "mart_customer_service_monthly",    "column": "loads_count",        "min": 0},
        {"table": "mart_customer_service_monthly",    "column": "revenue",            "min": 0, "money": true},

        {"table": "mart_truck_cost_monthly",          "column": "fuel_cost",          "min": 0, "money": true},
        {"table": "mart_truck_cost_monthly",          "column": "maintenance_cost",   "min": 0, "money": true},
        {"table": "mart_truck_cost_monthly",          "column": "downtime_hours",     "min": 0}
    ]'::JSONB;

    -- ---------- working variables ----------
    rl              RECORD;
    v_tbl           TEXT;
    v_col           TEXT;
    v_label         TEXT;
    v_rel           TEXT;
    v_oid           REGCLASS;
    v_min           TEXT;
    v_max           TEXT;
    v_gt0           BOOLEAN;
    v_money         BOOLEAN;
    v_nullable      BOOLEAN;
    v_cat           TEXT;
    v_base          OID;
    v_type          TEXT;
    v_inner         TEXT;
    v_below         TEXT;
    v_above         TEXT;
    v_gt0_pred      TEXT;
    v_sql           TEXT;
    v_res           JSONB;
    v_n             BIGINT;
    v_checked       INT    := 0;
    v_skipped       INT    := 0;
    v_violations    TEXT[] := ARRAY[]::TEXT[];
BEGIN
    -- ======================================================
    -- DQ loop: one iteration per configured numeric column
    -- ======================================================
    FOR rl IN
        SELECT x.j, x.ord
        FROM   jsonb_array_elements(v_rules) WITH ORDINALITY AS x(j, ord)
        ORDER  BY x.ord
    LOOP
        v_tbl      := rl.j ->> 'table';
        v_col      := rl.j ->> 'column';
        v_min      := rl.j ->> 'min';
        v_max      := rl.j ->> 'max';
        v_gt0      := COALESCE((rl.j ->> 'gt0')::BOOLEAN,      FALSE);
        v_money    := COALESCE((rl.j ->> 'money')::BOOLEAN,    FALSE);
        v_nullable := COALESCE((rl.j ->> 'nullable')::BOOLEAN, TRUE);
        v_label    := format('%s.%s', v_tbl, v_col);
        v_rel      := format('%I.%I', v_schema, v_tbl);

        -- ---- check 1: table and column exist ----
        v_oid := to_regclass(v_rel);
        IF v_oid IS NULL THEN
            v_violations := v_violations || format('%s: table %s not found (skipped)', v_label, v_rel);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        SELECT bt.typcategory::TEXT, bt.oid, format_type(a.atttypid, a.atttypmod)
        INTO   v_cat, v_base, v_type
        FROM   pg_attribute a
        JOIN   pg_type t  ON t.oid = a.atttypid
        JOIN   pg_type bt ON bt.oid = CASE WHEN t.typtype = 'd' THEN t.typbasetype ELSE t.oid END
        WHERE  a.attrelid = v_oid::OID
          AND  a.attname  = v_col
          AND  a.attnum   > 0
          AND  NOT a.attisdropped;

        IF NOT FOUND THEN
            v_violations := v_violations || format('%s: column not found (skipped)', v_label);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        -- ---- check 2: numeric, or text holding a number ----
        IF v_cat NOT IN ('N', 'S') THEN
            v_violations := v_violations || format(
                '%s: type is %s, expected numeric or text (skipped)', v_label, v_type);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        -- ---- check 3: money columns must not be float ----
        IF v_money AND v_base IN ('float4'::regtype::OID, 'float8'::regtype::OID) THEN
            v_violations := v_violations || format(
                '%s: money column has float type %s, use numeric/decimal', v_label, v_type);
        END IF;

        -- ---- per-row inner query: is_null, is_bad (unparseable), v (numeric), raw ----
        IF v_cat = 'N' THEN
            v_inner := format($q$
                SELECT (%1$I IS NULL) AS is_null,
                       false          AS is_bad,
                       %1$I::numeric  AS v,
                       %1$I::text     AS raw
                FROM   %2$s
            $q$, v_col, v_rel);
        ELSE
            v_inner := format($q$
                SELECT (%1$I IS NULL) AS is_null,
                       (%1$I IS NOT NULL AND NOT (btrim(%1$I::text) ~ %3$L)) AS is_bad,
                       CASE WHEN btrim(%1$I::text) ~ %3$L
                            THEN btrim(%1$I::text)::numeric END AS v,
                       %1$I::text     AS raw
                FROM   %2$s
            $q$, v_col, v_rel, v_num_regex);
        END IF;

        -- ---- bound predicates ----
        v_below    := CASE WHEN v_min IS NULL THEN 'false'
                           ELSE format('v < (%L)::numeric', v_min) END;
        v_above    := CASE WHEN v_max IS NULL THEN 'false'
                           ELSE format('v > (%L)::numeric', v_max) END;
        -- values already below min are reported by the min check, not twice
        v_gt0_pred := CASE WHEN v_gt0 THEN format('v <= 0 AND NOT (%s)', v_below)
                           ELSE 'false' END;

        -- ---- one scan per column ----
        v_sql := format($q$
            SELECT to_jsonb(q) FROM (
                SELECT count(*) FILTER (WHERE is_null)   AS n_null,
                       count(*) FILTER (WHERE is_bad)    AS n_bad,
                       count(*) FILTER (WHERE %1$s)      AS n_below,
                       count(*) FILTER (WHERE %2$s)      AS n_above,
                       count(*) FILTER (WHERE %3$s)      AS n_gt0,
                       min(raw) FILTER (WHERE is_bad)    AS bad_lo,
                       max(raw) FILTER (WHERE is_bad)    AS bad_hi,
                       (min(v)  FILTER (WHERE %1$s))::text AS lowest,
                       (max(v)  FILTER (WHERE %2$s))::text AS highest
                FROM (%4$s) x
            ) q
        $q$, v_below, v_above, v_gt0_pred, v_inner);

        EXECUTE v_sql INTO v_res;
        v_checked := v_checked + 1;

        -- ---- check 4: NULL values (opt-in, default allowed) ----
        v_n := (v_res ->> 'n_null')::BIGINT;
        IF v_n > 0 AND NOT v_nullable THEN
            v_violations := v_violations || format('%s: %s NULL value(s)', v_label, v_n);
        END IF;

        -- ---- check 5: text values that do not parse ----
        v_n := (v_res ->> 'n_bad')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s non-numeric value(s) (incl. blank), e.g. %s%s',
                v_label, v_n,
                quote_literal(v_res ->> 'bad_lo'),
                CASE WHEN v_res ->> 'bad_hi' IS DISTINCT FROM v_res ->> 'bad_lo'
                     THEN ', ' || quote_literal(v_res ->> 'bad_hi') ELSE '' END);
        END IF;

        -- ---- check 6: bounds ----
        v_n := (v_res ->> 'n_below')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s value(s) below %s (lowest: %s)',
                v_label, v_n, v_min, v_res ->> 'lowest');
        END IF;

        v_n := (v_res ->> 'n_above')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s value(s) above %s (highest: %s)',
                v_label, v_n, v_max, v_res ->> 'highest');
        END IF;

        -- ---- check 7: strictly greater than zero ----
        v_n := (v_res ->> 'n_gt0')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s value(s) not greater than zero', v_label, v_n);
        END IF;
    END LOOP;

    -- ======================================================
    -- Verdict
    -- ======================================================
    IF array_length(v_violations, 1) > 0 THEN
        RAISE EXCEPTION E'FOUND BAD DATA: schema "%", % violation(s); % column(s) checked, % skipped\nChecked: schema=%, checked=%, skipped=%\nViolations:\n  - %',
            v_schema,
            array_length(v_violations, 1),
            v_checked,
            v_skipped,
            v_schema,
            v_checked,
            v_skipped,
            array_to_string(v_violations, E'\n  - ');
    END IF;

    RAISE NOTICE 'Numeric range check passed: % column(s) checked in schema "%"',
        v_checked, v_schema;
END
$$;
