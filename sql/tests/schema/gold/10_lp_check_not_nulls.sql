-- ============================================================
-- Script Name : 10_lp_check_not_nulls.sql
-- Purpose     : Validate that gold columns declared not_null in
--               dbt/models/gold/schema.yml hold no NULLs.
--               Fails with a single error that lists all
--               violations.
-- Config      : v_not_null, table -> columns that must be
--               non-NULL, mirroring the not_null tests in
--               dbt/models/gold/schema.yml
-- Checks      : 1. Table exists
--               2. Column exists
--               3. No NULL values (one pass per table, all
--                  columns counted together)
-- Behavior    : NULLs are counted per column; example key
--               values are reported when the table has a PK
--               or a unique index (gold tables have no declared
--               PK constraint; see 02_lp_check_primary_keys.sql).
--               Missing tables or columns are reported and
--               skipped; all violations are collected before
--               raising.
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema         CONSTANT TEXT := 'gold';
    v_example_limit  CONSTANT INT  := 5;     -- max distinct key examples shown per column

    -- one entry per table: columns with a not_null test in the schema.yml
    v_not_null       CONSTANT JSONB := '{
        "dim_date":             ["date_key"],
        "dim_customers":        ["customer_key", "customer_id"],
        "dim_drivers":          ["driver_key", "driver_id"],
        "dim_equipment":        ["equipment_key", "equipment_id", "equipment_type"],
        "dim_facilities":       ["facility_key", "facility_id"],
        "dim_routes":           ["route_key", "route_id"],
        "fct_shipments":        ["shipment_key", "customer_key", "route_key", "driver_key",
                                 "truck_key", "trailer_key", "load_date_key", "dispatch_date_key"],
        "fct_delivery_events":  ["event_key", "event_id", "facility_key", "driver_key", "truck_key",
                                 "customer_key", "scheduled_date_key", "actual_date_key"],
        "fct_fleet_events":     ["event_key", "event_id", "event_category", "source_record_id",
                                 "truck_key", "driver_key", "event_date_key"]
    }'::JSONB;

    -- ---------- working variables ----------
    r               RECORD;
    v_table         TEXT;
    v_col           TEXT;
    v_label         TEXT;
    v_rel           TEXT;
    v_oid           REGCLASS;
    v_cols          TEXT[];
    v_pk            TEXT[];
    v_key_expr      TEXT;
    v_sel           TEXT;
    v_sql           TEXT;
    v_res           JSONB;
    v_examples      TEXT;
    v_n             BIGINT;
    v_checked       INT    := 0;
    v_skipped       INT    := 0;
    v_violations    TEXT[] := ARRAY[]::TEXT[];
BEGIN
    -- ======================================================
    -- DQ loop: one iteration per configured table
    -- ======================================================
    FOR r IN
        SELECT x.ord, x.k AS table_name, x.v AS cols
        FROM   jsonb_each(v_not_null) WITH ORDINALITY AS x(k, v, ord)
        ORDER  BY x.ord
    LOOP
        v_table := r.table_name;
        v_rel   := format('%I.%I', v_schema, v_table);
        v_oid   := to_regclass(v_rel);
        v_pk    := NULL;
        v_key_expr := NULL;

        -- ---- check 1: table exists ----
        IF v_oid IS NULL THEN
            v_violations := v_violations || format('%s: table not found (skipped)', v_rel);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        SELECT array_agg(a.attname::TEXT ORDER BY k.ord)
        INTO   v_pk
        FROM   pg_index i
        CROSS  JOIN LATERAL unnest(i.indkey::SMALLINT[]) WITH ORDINALITY AS k(attnum, ord)
        JOIN   pg_attribute a ON a.attrelid = i.indrelid
                             AND a.attnum   = k.attnum
                             AND a.attnum   > 0
        WHERE  i.indrelid = v_oid::OID
          AND  (i.indisprimary OR i.indisunique);

        IF v_pk IS NOT NULL THEN
            SELECT format('concat_ws(''|'', %s)', string_agg(format('%I', c), ', '))
            INTO   v_key_expr
            FROM   unnest(v_pk) AS t(c);
        END IF;

        -- ---- check 2: columns exist ----
        SELECT array_agg(c)
        INTO   v_cols
        FROM   unnest(ARRAY(SELECT jsonb_array_elements_text(r.cols))) AS t(c)
        WHERE  EXISTS (
            SELECT 1
            FROM   pg_attribute a
            WHERE  a.attrelid = v_oid::OID
              AND  a.attname  = c
              AND  a.attnum   > 0
              AND  NOT a.attisdropped
        );

        FOREACH v_col IN ARRAY ARRAY(
            SELECT jsonb_array_elements_text(r.cols)
        ) LOOP
            IF NOT EXISTS (
                SELECT 1
                FROM   pg_attribute a
                WHERE  a.attrelid = v_oid::OID
                  AND  a.attname  = v_col
                  AND  a.attnum   > 0
                  AND  NOT a.attisdropped
            ) THEN
                v_violations := v_violations || format('%s.%s: column not found (skipped)',
                                    v_rel, v_col);
                v_skipped := v_skipped + 1;
            END IF;
        END LOOP;

        IF v_cols IS NULL THEN
            CONTINUE;
        END IF;

        -- ---- check 3: NULL counts for every column in one pass ----
        SELECT string_agg(format('count(*) FILTER (WHERE %I IS NULL) AS %I', c, 'n_' || c), ', ')
        INTO   v_sel
        FROM   unnest(v_cols) AS t(c);

        v_sql  := format('SELECT to_jsonb(q) FROM (SELECT %s FROM %s) q', v_sel, v_rel);
        EXECUTE v_sql INTO v_res;

        FOREACH v_col IN ARRAY v_cols LOOP
            v_checked := v_checked + 1;
            v_n := (v_res ->> ('n_' || v_col))::BIGINT;
            CONTINUE WHEN v_n = 0;

            v_label    := format('%s.%s.%s', v_schema, v_table, v_col);
            v_examples := NULL;

            IF v_key_expr IS NOT NULL THEN
                v_sql := format($q$
                    SELECT (SELECT string_agg(quote_literal(v), ', ' ORDER BY v)
                              FROM (SELECT DISTINCT %1$s AS v FROM %2$s
                                    WHERE %3$I IS NULL
                                    ORDER BY v LIMIT %4$s) t) AS examples
                $q$, v_key_expr, v_rel, v_col, v_example_limit);
                EXECUTE v_sql INTO v_examples;
            END IF;

            v_violations := v_violations || format(
                '%s: %s NULL value(s)%s',
                v_label, v_n,
                CASE WHEN v_examples IS NOT NULL
                     THEN ', e.g. key ' || v_examples ELSE '' END);
        END LOOP;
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

    RAISE NOTICE 'Not-null check passed: % column(s) checked in schema "%"',
        v_checked, v_schema;
END
$$;
