-- ============================================================
-- Script Name : 02_lp_check_primary_keys.sql
-- Purpose     : Validate primary keys on every table in the silver
--               schema. Fails with a single error that lists all
--               violations.
-- Key lookup  : 1. Declared primary key constraint
--               2. v_key_overrides (explicit business key)
--               3. Otherwise the table is reported as a violation
-- Checks      : 1. Key defined for every table
--               2. Declared PK index is valid
--               3. Configured key columns actually exist
--               4. No NULL values in any key column
--               5. No blank strings in text key columns
--               6. No duplicate key values
-- Note        : silver tables carry no declared PK constraint; the
--               keys below mirror the unique/not_null tests in
--               dbt/models/silver/schema.yml
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema         CONSTANT TEXT   := 'silver';
    v_exempt_tables  CONSTANT TEXT[] := ARRAY[]::TEXT[];
    v_key_overrides  CONSTANT JSONB  := '{
        "customers":            ["customer_id"],
        "delivery_events":      ["event_id"],
        "drivers":              ["driver_id"],
        "facilities":           ["facility_id"],
        "fuel_purchases":       ["fuel_purchase_id"],
        "loads":                ["load_id"],
        "maintenance_records":  ["maintenance_id"],
        "routes":               ["route_id"],
        "safety_incidents":     ["incident_id"],
        "trailers":             ["trailer_id"],
        "trips":                ["trip_id"],
        "trucks":               ["truck_id"]
    }'::JSONB;

    -- ---------- working variables ----------
    r               RECORD;
    v_key_cols      TEXT[];
    v_key_source    TEXT;
    v_pk_valid      BOOLEAN;
    v_missing       TEXT[];
    v_col           TEXT;
    v_is_text       BOOLEAN;
    v_cnt           BIGINT;
    v_col_list      TEXT;
    v_not_null_pred TEXT;
    v_violations    TEXT[] := ARRAY[]::TEXT[];
    v_tables_seen   INT    := 0;
    v_orphans       TEXT[];
BEGIN
    -- ======================================================
    -- DQ loop: one iteration per base table in the schema
    -- ======================================================
    FOR r IN
        SELECT c.oid AS rel_oid, c.relname::TEXT AS table_name
        FROM   pg_class c
        JOIN   pg_namespace n ON n.oid = c.relnamespace
        WHERE  n.nspname = v_schema
          AND  c.relkind IN ('r', 'p')          -- tables + partitioned parents
          AND  NOT c.relispartition             -- skip child partitions
          AND  c.relname <> ALL (v_exempt_tables)
        ORDER  BY c.relname
    LOOP
        v_tables_seen := v_tables_seen + 1;
        v_key_cols    := NULL;
        v_key_source  := NULL;
        v_pk_valid    := NULL;

        -- ---- key lookup 1: declared primary key ----
        SELECT array_agg(a.attname::TEXT ORDER BY k.ord),
               bool_and(i.indisvalid)
        INTO   v_key_cols, v_pk_valid
        FROM   pg_index i
        CROSS  JOIN LATERAL unnest(i.indkey::SMALLINT[]) WITH ORDINALITY AS k(attnum, ord)
        JOIN   pg_attribute a
               ON a.attrelid = i.indrelid AND a.attnum = k.attnum
        WHERE  i.indrelid = r.rel_oid
          AND  i.indisprimary;

        IF v_key_cols IS NOT NULL THEN
            v_key_source := 'declared PK';

            -- check 2: declared PK index must be valid
            IF NOT COALESCE(v_pk_valid, FALSE) THEN
                v_violations := v_violations || format(
                    '%I.%I: declared primary key index is INVALID (rebuild it)',
                    v_schema, r.table_name);
            END IF;
        ELSE
            -- ---- key lookup 2: explicit override ----
            IF jsonb_exists(v_key_overrides, r.table_name) THEN
                SELECT array_agg(t.col ORDER BY t.ord)
                INTO   v_key_cols
                FROM   jsonb_array_elements_text(v_key_overrides -> r.table_name)
                       WITH ORDINALITY AS t(col, ord);

                IF v_key_cols IS NOT NULL THEN
                    v_key_source := 'override';
                END IF;
            END IF;
        END IF;

        -- ---- check 1: key defined for every table ----
        IF v_key_cols IS NULL THEN
            v_violations := v_violations || format(
                '%I.%I: no primary key declared and no entry in v_key_overrides',
                v_schema, r.table_name);
            CONTINUE;
        END IF;

        -- ---- check 3: configured key columns must exist ----
        SELECT array_agg(k.col)
        INTO   v_missing
        FROM   unnest(v_key_cols) AS k(col)
        WHERE  NOT EXISTS (
                   SELECT 1
                   FROM   pg_attribute a
                   WHERE  a.attrelid   = r.rel_oid
                     AND  a.attname    = k.col
                     AND  a.attnum     > 0
                     AND  NOT a.attisdropped);

        IF v_missing IS NOT NULL THEN
            v_violations := v_violations || format(
                '%I.%I: key column(s) not found (%s): %s',
                v_schema, r.table_name, v_key_source, array_to_string(v_missing, ', '));
            CONTINUE;   -- cannot run data checks without the columns
        END IF;

        -- ---- per-column checks: NULLs and blank strings ----
        FOREACH v_col IN ARRAY v_key_cols LOOP
            -- check 4: NULL values
            EXECUTE format('SELECT count(*) FROM %I.%I WHERE %I IS NULL',
                           v_schema, r.table_name, v_col)
            INTO v_cnt;

            IF v_cnt > 0 THEN
                v_violations := v_violations || format(
                    '%I.%I: key column %I has %s NULL value(s)',
                    v_schema, r.table_name, v_col, v_cnt);
            END IF;

            -- check 5: blank strings (text-like columns only)
            SELECT a.atttypid IN ('text'::regtype, 'varchar'::regtype, 'bpchar'::regtype)
            INTO   v_is_text
            FROM   pg_attribute a
            WHERE  a.attrelid = r.rel_oid
              AND  a.attname  = v_col;

            IF v_is_text THEN
                EXECUTE format('SELECT count(*) FROM %I.%I WHERE btrim(%I) = %L',
                               v_schema, r.table_name, v_col, '')
                INTO v_cnt;

                IF v_cnt > 0 THEN
                    v_violations := v_violations || format(
                        '%I.%I: key column %I has %s blank string value(s)',
                        v_schema, r.table_name, v_col, v_cnt);
                END IF;
            END IF;
        END LOOP;

        -- ---- check 6: duplicate key values ----
        -- Rows with a NULL in any key column are excluded here so they are
        -- reported once (check 4) instead of also showing up as duplicates.
        SELECT string_agg(format('%I', c), ', ' ORDER BY ord),
               string_agg(format('%I IS NOT NULL', c), ' AND ' ORDER BY ord)
        INTO   v_col_list, v_not_null_pred
        FROM   unnest(v_key_cols) WITH ORDINALITY AS u(c, ord);

        EXECUTE format(
            'SELECT count(*) FROM (
                 SELECT 1
                 FROM   %I.%I
                 WHERE  %s
                 GROUP  BY %s
                 HAVING count(*) > 1
             ) d',
            v_schema, r.table_name, v_not_null_pred, v_col_list)
        INTO v_cnt;

        IF v_cnt > 0 THEN
            v_violations := v_violations || format(
                '%I.%I: %s duplicate key value(s) on (%s) [%s]',
                v_schema, r.table_name, v_cnt, v_col_list, v_key_source);
        END IF;
    END LOOP;

    -- ======================================================
    -- Stale config warning (does not fail the run)
    -- ======================================================
    SELECT array_agg(o.key ORDER BY o.key)
    INTO   v_orphans
    FROM   jsonb_object_keys(v_key_overrides) AS o(key)
    WHERE  NOT EXISTS (
               SELECT 1
               FROM   pg_class c
               JOIN   pg_namespace n ON n.oid = c.relnamespace
               WHERE  n.nspname = v_schema
                 AND  c.relname = o.key
                 AND  c.relkind IN ('r', 'p'));

    IF v_orphans IS NOT NULL THEN
        RAISE NOTICE 'v_key_overrides has entries for tables not found in schema %: %',
            v_schema, array_to_string(v_orphans, ', ');
    END IF;

    -- ======================================================
    -- Verdict
    -- ======================================================
    IF array_length(v_violations, 1) > 0 THEN
        RAISE EXCEPTION E'FOUND BAD DATA: schema "%", % violation(s); % table(s) checked\nChecked: schema=%, checked=%\nViolations:\n  - %',
            v_schema,
            array_length(v_violations, 1),
            v_tables_seen,
            v_schema,
            v_tables_seen,
            array_to_string(v_violations, E'\n  - ');
    END IF;

    RAISE NOTICE 'Primary key check passed: % table(s) checked in schema "%"',
        v_tables_seen, v_schema;
END
$$;
