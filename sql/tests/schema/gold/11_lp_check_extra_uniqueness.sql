-- ============================================================
-- Script Name : 11_lp_check_extra_uniqueness.sql
-- Purpose     : Hand-written uniqueness invariants beyond the
--               dbt `unique` tests in dbt/models/gold/schema.yml.
--               One error lists all violations.
-- Checks      : 1. Table and column(s) exist
--               2. Key is unique (SQL UNIQUE semantics: rows with a
--                  NULL in any key column are not compared;
--                  optional "normalize": true compares
--                  lower(btrim(value::text)))
-- Scope       : additional invariants only; primary keys are covered
--               by 02_lp_check_primary_keys.sql and dbt `unique`
--               keys by 08_lp_check_duplicate_rows.sql
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema         CONSTANT TEXT := 'gold';

    v_unique_rules   CONSTANT JSONB := '[
        {"table": "dim_date",            "columns": ["date_day"]},
        {"table": "dim_routes",          "columns": ["origin_city", "origin_state",
                                                     "destination_city", "destination_state"],
                                        "normalize": true},
        {"table": "fct_delivery_events", "columns": ["event_id"]},
        {"table": "fct_fleet_events",    "columns": ["event_category", "source_record_id"]}
    ]'::JSONB;

    -- ---------- working variables ----------
    kr              RECORD;
    v_rel           TEXT;
    v_oid           REGCLASS;
    v_key_cols      TEXT[];
    v_normalize     BOOLEAN;
    v_col           TEXT;
    v_missing       TEXT[];
    v_key_expr      TEXT;
    v_not_null      TEXT;
    v_label         TEXT;
    v_sql           TEXT;
    v_res           JSONB;
    v_groups        BIGINT;
    v_keys_checked  INT    := 0;
    v_skipped       INT    := 0;
    v_violations    TEXT[] := ARRAY[]::TEXT[];
BEGIN
    -- ======================================================
    -- DQ loop: one iteration per configured unique key
    -- ======================================================
    FOR kr IN
        SELECT x.j, x.ord
        FROM   jsonb_array_elements(v_unique_rules) WITH ORDINALITY AS x(j, ord)
        ORDER  BY x.ord
    LOOP
        v_key_cols  := ARRAY(SELECT jsonb_array_elements_text(kr.j -> 'columns'));
        v_normalize := COALESCE((kr.j ->> 'normalize')::BOOLEAN, FALSE);
        v_label     := format('%s (%s)', kr.j ->> 'table', array_to_string(v_key_cols, ', '));
        v_rel       := format('%I.%I', v_schema, kr.j ->> 'table');

        IF COALESCE(array_length(v_key_cols, 1), 0) = 0 THEN
            v_violations := v_violations || format('%s: key has no columns (skipped)', v_label);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        -- ---- check 1: table and columns exist ----
        v_oid := to_regclass(v_rel);
        IF v_oid IS NULL THEN
            v_violations := v_violations || format('%s: table %s not found (skipped)', v_label, v_rel);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        SELECT array_agg(k.col ORDER BY k.ord)
        INTO   v_missing
        FROM   unnest(v_key_cols) WITH ORDINALITY AS k(col, ord)
        WHERE  NOT EXISTS (SELECT 1
                           FROM   pg_attribute a
                           WHERE  a.attrelid = v_oid::OID
                             AND  a.attname  = k.col
                             AND  a.attnum   > 0
                             AND  NOT a.attisdropped);

        IF v_missing IS NOT NULL THEN
            v_violations := v_violations || format('%s: key column(s) not found: %s (skipped)',
                                v_label, array_to_string(v_missing, ', '));
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        -- ---- check 2: uniqueness, one scan per key ----
        v_key_expr := '';
        v_not_null := '';
        FOREACH v_col IN ARRAY v_key_cols LOOP
            v_key_expr := v_key_expr
                          || CASE WHEN v_key_expr = '' THEN '' ELSE ', ' END
                          || CASE WHEN v_normalize THEN format('lower(btrim(%I::text))', v_col)
                                  ELSE format('%I', v_col) END;
            v_not_null := v_not_null
                          || CASE WHEN v_not_null = '' THEN '' ELSE ' AND ' END
                          || format('%I IS NOT NULL', v_col);
        END LOOP;

        v_sql := format($q$
            WITH d AS (
                SELECT ROW(%1$s)::text AS k, count(*) AS n
                FROM   %2$s
                WHERE  %3$s
                GROUP  BY 1
                HAVING count(*) > 1
            )
            SELECT to_jsonb(q) FROM (
                SELECT count(*)                        AS n_groups,
                       COALESCE(sum(n), 0)::bigint     AS n_rows,
                       (SELECT k || '  x' || n
                        FROM   d ORDER BY n DESC, k LIMIT 1) AS worst
                FROM   d
            ) q
        $q$, v_key_expr, v_rel, v_not_null);

        EXECUTE v_sql INTO v_res;
        v_keys_checked := v_keys_checked + 1;
        v_groups := (v_res ->> 'n_groups')::BIGINT;

        IF v_groups > 0 THEN
            v_violations := v_violations || format(
                '%s: key not unique, %s duplicate value(s) covering %s row(s), worst: %s',
                v_label, v_groups, v_res ->> 'n_rows', v_res ->> 'worst');
        END IF;
    END LOOP;

    -- ======================================================
    -- Verdict
    -- ======================================================
    IF array_length(v_violations, 1) > 0 THEN
        RAISE EXCEPTION E'FOUND BAD DATA: schema "%", % violation(s); % key(s) checked, % skipped\nChecked: schema=%, checked=%, skipped=%\nViolations:\n  - %',
            v_schema,
            array_length(v_violations, 1),
            v_keys_checked,
            v_skipped,
            v_schema,
            v_keys_checked,
            v_skipped,
            array_to_string(v_violations, E'\n  - ');
    END IF;

    RAISE NOTICE 'Extra uniqueness check passed: % key(s) checked in schema "%"',
        v_keys_checked, v_schema;
END
$$;
