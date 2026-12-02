-- ============================================================
-- Script Name : 05_lp_check_business_rules.sql
-- Purpose     : Validate logical/temporal consistency on the bronze
--               schema. Fails with a single error that lists all
--               violations.
-- Checks      : 1. Intra-table date order (later >= earlier)
--               2. Arithmetic identity (components sum to total;
--                  also supports product and ratio identities)
-- Note        : text date/numeric columns are compared after a guarded
--               cast (regex + calendar check, no EXCEPTION block);
--               values that cannot be parsed are skipped here, so run
--               03_lp_check_bad_dates.sql first so the text values are
--               known to be valid ISO dates
-- Note        : Rows where any column of a rule is NULL / unparseable
--               are not evaluated by that rule.
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema         CONSTANT TEXT := 'bronze';
    v_example_limit  CONSTANT INT  := 5;     -- max example rows shown per rule

    -- Check 1: "later" must be >= "earlier" (NULLs skipped)
    v_date_rules     CONSTANT JSONB := '[
        {"table": "mysql__drivers", "key": "driver_id", "earlier": "date_of_birth", "later": "hire_date"},
        {"table": "mysql__drivers", "key": "driver_id", "earlier": "hire_date",     "later": "termination_date"}
    ]'::JSONB;

    -- Check 2: total ~= parts combined with op (sum | product | ratio), within tol
    --   sum     : total = p1 + p2 + ...
    --   product : total = p1 * p2 * ...
    --   ratio   : total = p1 / p2        (exactly two parts)
    v_identity_rules CONSTANT JSONB := '[
        {"table": "mongo__maintenance_records", "key": "maintenance_id",
         "total": "total_cost", "op": "sum", "parts": ["labor_cost", "parts_cost"], "tol": 0.01},

        {"table": "mongo__safety_incidents", "key": "incident_id",
         "total": "claim_amount", "op": "sum", "parts": ["vehicle_damage_cost", "cargo_damage_cost"], "tol": 0.01},

        {"table": "mysql__fuel_purchases", "key": "fuel_purchase_id",
         "total": "total_cost", "op": "product", "parts": ["gallons", "price_per_gallon"], "tol": 0.01},

        {"table": "mysql__trips", "key": "trip_id",
         "total": "average_mpg", "op": "ratio", "parts": ["actual_distance_miles", "fuel_gallons_used"], "tol": 0.05}
    ]'::JSONB;

    -- Guarded casts for text columns. {c} is replaced by btrim(<column>::text).
    -- Every cast sits inside a CASE branch that is only reached after the
    -- regex / calendar tests pass, so no value can raise an error.
    v_tpl_date CONSTANT TEXT := $t$
        CASE WHEN {c} ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])([ T]|$)'
             THEN CASE WHEN substr({c}, 1, 4)::int >= 1
                        AND substr({c}, 9, 2)::int <= CASE substr({c}, 6, 2)
                                WHEN '02' THEN 28 + (mod(substr({c}, 1, 4)::int, 4) = 0
                                                 AND (mod(substr({c}, 1, 4)::int, 100) <> 0
                                                      OR mod(substr({c}, 1, 4)::int, 400) = 0))::int
                                WHEN '04' THEN 30
                                WHEN '06' THEN 30
                                WHEN '09' THEN 30
                                WHEN '11' THEN 30
                                ELSE 31 END
                       THEN substr({c}, 1, 10)::date END
        END
    $t$;
    v_tpl_num  CONSTANT TEXT := $t$
        CASE WHEN {c} ~ '^[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)$' THEN {c}::numeric END
    $t$;

    -- ---------- working variables ----------
    rl              RECORD;
    v_tbl           TEXT;
    v_key           TEXT;
    v_op            TEXT;
    v_symbol        TEXT;
    v_tol           NUMERIC;
    v_valtype       TEXT;      -- 'D' date rules, 'N' numeric rules (pg_type.typcategory)
    v_cols          TEXT[];
    v_exprs         TEXT[];
    v_problems      TEXT[];
    v_label         TEXT;
    v_rel           TEXT;
    v_oid           REGCLASS;
    v_cat           TEXT;
    v_type          TEXT;
    v_expr          TEXT;
    v_select        TEXT;
    v_ok            TEXT;
    v_bad           TEXT;
    v_expected      TEXT;
    v_detail        TEXT;
    v_sql           TEXT;
    v_res           JSONB;
    v_n_bad         BIGINT;
    v_n_checked     BIGINT;
    v_examples      TEXT;
    i               INT;
    v_checked       INT    := 0;
    v_skipped       INT    := 0;
    v_violations    TEXT[] := ARRAY[]::TEXT[];
BEGIN
    -- ======================================================
    -- DQ loop: one iteration per configured business rule
    -- ======================================================
    FOR rl IN
        SELECT 'date_order'::TEXT AS kind, x.j, x.ord
        FROM   jsonb_array_elements(v_date_rules) WITH ORDINALITY AS x(j, ord)
        UNION ALL
        SELECT 'identity', y.j, y.ord
        FROM   jsonb_array_elements(v_identity_rules) WITH ORDINALITY AS y(j, ord)
        ORDER  BY kind, ord
    LOOP
        v_tbl      := rl.j ->> 'table';
        v_key      := rl.j ->> 'key';
        v_problems := ARRAY[]::TEXT[];
        v_exprs    := ARRAY[]::TEXT[];

        -- ---- rule setup ----
        IF rl.kind = 'date_order' THEN
            v_cols    := ARRAY[rl.j ->> 'earlier', rl.j ->> 'later'];
            v_valtype := 'D';
            v_label   := format('%s: %s must be >= %s', v_tbl, v_cols[2], v_cols[1]);
        ELSE
            v_op      := rl.j ->> 'op';
            v_cols    := ARRAY[rl.j ->> 'total']
                         || ARRAY(SELECT jsonb_array_elements_text(rl.j -> 'parts'));
            v_valtype := 'N';
            v_tol     := COALESCE((rl.j ->> 'tol')::NUMERIC, 0.01);
            v_symbol  := CASE v_op WHEN 'sum'     THEN ' + '
                                   WHEN 'product' THEN ' * '
                                   WHEN 'ratio'   THEN ' / ' END;

            IF v_symbol IS NULL
               OR array_length(v_cols, 1) < 3
               OR (v_op = 'ratio' AND array_length(v_cols, 1) <> 3) THEN
                v_violations := v_violations || format(
                    '%s: invalid identity rule config (op=%s, %s column(s)) (skipped)',
                    v_tbl, v_op, array_length(v_cols, 1));
                v_skipped := v_skipped + 1;
                CONTINUE;
            END IF;

            v_label := format('%s: %s = %s', v_tbl, v_cols[1],
                              array_to_string(v_cols[2:array_length(v_cols, 1)], v_symbol));
        END IF;

        -- ---- table exists ----
        v_rel := format('%I.%I', v_schema, v_tbl);
        v_oid := to_regclass(v_rel);

        IF v_oid IS NULL THEN
            v_violations := v_violations || format('%s: table %s not found (skipped)', v_label, v_rel);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        -- ---- key column exists (used to identify offending rows) ----
        IF NOT EXISTS (SELECT 1
                       FROM   pg_attribute a
                       WHERE  a.attrelid = v_oid::OID
                         AND  a.attname  = v_key
                         AND  a.attnum   > 0
                         AND  NOT a.attisdropped) THEN
            v_problems := v_problems || format('key column %s not found', v_key);
        END IF;

        -- ---- rule columns exist and are comparable; build guarded expressions ----
        FOR i IN 1 .. array_length(v_cols, 1) LOOP
            SELECT bt.typcategory::TEXT, format_type(a.atttypid, a.atttypmod)
            INTO   v_cat, v_type
            FROM   pg_attribute a
            JOIN   pg_type t  ON t.oid = a.atttypid
            JOIN   pg_type bt ON bt.oid = CASE WHEN t.typtype = 'd' THEN t.typbasetype ELSE t.oid END
            WHERE  a.attrelid = v_oid::OID
              AND  a.attname  = v_cols[i]
              AND  a.attnum   > 0
              AND  NOT a.attisdropped;

            IF NOT FOUND THEN
                v_problems := v_problems || format('column %s not found', v_cols[i]);
                v_exprs    := array_append(v_exprs, NULL);
            ELSIF v_cat = 'S' THEN
                -- text column: guarded cast
                v_expr := replace(CASE v_valtype WHEN 'D' THEN v_tpl_date ELSE v_tpl_num END,
                                  '{c}', format('btrim(%I::text)', v_cols[i]));
                v_exprs := array_append(v_exprs, v_expr);
            ELSIF v_cat = v_valtype THEN
                -- already a date/timestamp or numeric type: plain cast
                v_expr := format(CASE v_valtype WHEN 'D' THEN '%I::date' ELSE '%I::numeric' END,
                                 v_cols[i]);
                v_exprs := array_append(v_exprs, v_expr);
            ELSE
                v_problems := v_problems || format('column %s has type %s, expected %s',
                                v_cols[i], v_type,
                                CASE v_valtype WHEN 'D' THEN 'date/timestamp or text' ELSE 'numeric or text' END);
                v_exprs := array_append(v_exprs, NULL);
            END IF;
        END LOOP;

        IF array_length(v_problems, 1) > 0 THEN
            v_violations := v_violations || format('%s: %s (skipped)',
                                v_label, array_to_string(v_problems, '; '));
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        -- ---- assemble the single-scan query ----
        v_select := '';
        v_ok     := '';
        FOR i IN 1 .. array_length(v_cols, 1) LOOP
            v_select := v_select || format(', %s AS c%s', v_exprs[i], i);
            v_ok     := v_ok || CASE WHEN i > 1 THEN ' AND ' ELSE '' END || format('c%s IS NOT NULL', i);
        END LOOP;

        IF rl.kind = 'date_order' THEN
            v_bad := 'c2 < c1';
        ELSE
            IF v_op = 'ratio' THEN
                v_expected := 'c2 / NULLIF(c3, 0)';
            ELSE
                SELECT string_agg('c' || g, v_symbol ORDER BY g)
                INTO   v_expected
                FROM   generate_series(2, array_length(v_cols, 1)) AS g;
            END IF;
            v_bad := format('abs(c1 - (%s)) > %s', v_expected, v_tol);
        END IF;

        -- row identifier + raw values of every column in the rule, for the examples
        v_detail := format('%L || coalesce(%I::text, %L)', v_key || '=', v_key, 'NULL');
        FOR i IN 1 .. array_length(v_cols, 1) LOOP
            v_detail := v_detail || ', '
                        || format('%L || coalesce(%I::text, %L)', v_cols[i] || '=', v_cols[i], 'NULL');
        END LOOP;
        v_detail := 'concat_ws(' || quote_literal(', ') || ', ' || v_detail || ')';

        v_sql := format($q$
            SELECT to_jsonb(q) FROM (
                SELECT count(*) FILTER (WHERE ok)  AS n_checked,
                       count(*) FILTER (WHERE bad) AS n_bad,
                       (array_agg(detail) FILTER (WHERE bad))[1:%1$s] AS examples
                FROM (
                    SELECT detail, (%2$s) AS ok, (%3$s) AS bad
                    FROM (SELECT %4$s AS detail %5$s FROM %6$s) s
                ) t
            ) q
        $q$, v_example_limit, v_ok, v_bad, v_detail, v_select, v_rel);

        EXECUTE v_sql INTO v_res;
        v_checked   := v_checked + 1;
        v_n_checked := (v_res ->> 'n_checked')::BIGINT;
        v_n_bad     := (v_res ->> 'n_bad')::BIGINT;

        IF v_n_checked = 0 THEN
            RAISE NOTICE '%: no evaluable rows (all NULL or unparseable)', v_label;
        END IF;

        IF v_n_bad > 0 THEN
            SELECT string_agg('[' || e || ']', ' ; ')
            INTO   v_examples
            FROM   jsonb_array_elements_text(v_res -> 'examples') AS e;

            v_violations := v_violations || format(
                '%s: %s of %s checked row(s) violate the rule, e.g. %s',
                v_label, v_n_bad, v_n_checked, v_examples);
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

    RAISE NOTICE 'Business rule check passed: % rule(s) checked in schema "%"',
        v_checked, v_schema;
END
$$;
