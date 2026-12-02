-- ============================================================
-- Script Name : 08_lp_check_duplicate_rows.sql
-- Purpose     : Fail on accidental double-loads and broken
--               business-key uniqueness. One error lists all
--               violations.
-- Checks      : 1. No exact duplicate rows (same source values
--                  loaded more than once, ignoring ingestion
--                  metadata)
--               2. Configured business keys are unique
-- Note        : full-row duplicates are detected across every
--               non-metadata column, so two loads of the same
--               source row are caught even in different batches
-- Note        : business keys follow SQL UNIQUE semantics: rows with
--               a NULL in any key column are not compared. Optional
--               "normalize": true compares lower(btrim(value::text)).
-- Note        : primary keys are covered by 02_lp_check_primary_keys.sql;
--               list only additional natural/business keys here.
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema         CONSTANT TEXT   := 'bronze';
    v_exempt_tables  CONSTANT TEXT[] := ARRAY[]::TEXT[];    -- skipped by check 1

    -- ingestion metadata: ignored when comparing full rows (check 1)
    v_meta_columns   CONSTANT TEXT[] := ARRAY['loaded_at', '_id', '_loaded_at',
                                              '_ingested_at', '_batch_id', '_source_file'];

    -- Check 2: additional business keys (a table may have several)
    v_business_keys  CONSTANT JSONB  := '[
        {"table": "mysql__drivers",          "columns": ["license_number"], "normalize": true},
        {"table": "mysql__trucks",           "columns": ["vin"],            "normalize": true},
        {"table": "mysql__trailers",         "columns": ["vin"],            "normalize": true},
        {"table": "mysql__trips",            "columns": ["load_id"]},
        {"table": "mysql__facilities",       "columns": ["facility_name"],  "normalize": true},
        {"table": "mysql__routes",           "columns": ["origin_city", "origin_state",
                                                          "destination_city", "destination_state"],
                                             "normalize": true},
        {"table": "mongo__delivery_events",  "columns": ["trip_id", "event_type"]}
    ]'::JSONB;

    -- ---------- working variables ----------
    r               RECORD;
    kr              RECORD;
    v_rel           TEXT;
    v_oid           REGCLASS;
    v_cols          TEXT;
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
    v_tables        INT    := 0;
    v_keys_checked  INT    := 0;
    v_skipped       INT    := 0;
    v_violations    TEXT[] := ARRAY[]::TEXT[];
BEGIN
    -- ======================================================
    -- Check 1 loop: exact duplicate rows, one scan per table
    -- ======================================================
    FOR r IN
        SELECT c.oid AS rel_oid, c.relname::TEXT AS table_name
        FROM   pg_class c
        JOIN   pg_namespace n ON n.oid = c.relnamespace
        WHERE  n.nspname = v_schema
          AND  c.relkind IN ('r', 'p')
          AND  NOT c.relispartition
          AND  c.relname <> ALL (v_exempt_tables)
        ORDER  BY c.relname
    LOOP
        v_rel := format('%I.%I', v_schema, r.table_name);

        -- every column except ingestion metadata
        SELECT string_agg(quote_ident(a.attname), ', ' ORDER BY a.attnum)
        INTO   v_cols
        FROM   pg_attribute a
        WHERE  a.attrelid = r.rel_oid
          AND  a.attnum   > 0
          AND  NOT a.attisdropped
          AND  a.attname::TEXT <> ALL (v_meta_columns);

        IF v_cols IS NULL THEN
            RAISE NOTICE '%: no non-metadata columns, duplicate-row check skipped', r.table_name;
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        -- row text keeps NULL distinct from '' and quotes embedded separators,
        -- so it is an exact fingerprint; md5 keeps the grouping key small
        v_sql := format($q$
            WITH d AS (
                SELECT md5(ROW(%1$s)::text)                AS h,
                       min(left(ROW(%1$s)::text, 200))     AS sample,
                       count(*)                            AS n
                FROM   %2$s
                GROUP  BY 1
                HAVING count(*) > 1
            )
            SELECT to_jsonb(q) FROM (
                SELECT count(*)                            AS n_groups,
                       COALESCE(sum(n), 0)::bigint         AS n_rows,
                       COALESCE(sum(n - 1), 0)::bigint     AS n_extra,
                       (SELECT sample || '  x' || n
                        FROM   d ORDER BY n DESC, h LIMIT 1) AS worst
                FROM   d
            ) q
        $q$, v_cols, v_rel);

        EXECUTE v_sql INTO v_res;
        v_tables := v_tables + 1;
        v_groups := (v_res ->> 'n_groups')::BIGINT;

        IF v_groups > 0 THEN
            v_violations := v_violations || format(
                '%s: %s exact duplicate group(s) covering %s row(s) (%s extra), worst: %s',
                r.table_name, v_groups, v_res ->> 'n_rows', v_res ->> 'n_extra', v_res ->> 'worst');
        END IF;
    END LOOP;

    -- ======================================================
    -- Check 2 loop: configured business keys, one scan per key
    -- ======================================================
    FOR kr IN
        SELECT x.j, x.ord
        FROM   jsonb_array_elements(v_business_keys) WITH ORDINALITY AS x(j, ord)
        ORDER  BY x.ord
    LOOP
        v_key_cols  := ARRAY(SELECT jsonb_array_elements_text(kr.j -> 'columns'));
        v_normalize := COALESCE((kr.j ->> 'normalize')::BOOLEAN, FALSE);
        v_label     := format('%s (%s)', kr.j ->> 'table', array_to_string(v_key_cols, ', '));
        v_rel       := format('%I.%I', v_schema, kr.j ->> 'table');

        IF COALESCE(array_length(v_key_cols, 1), 0) = 0 THEN
            v_violations := v_violations || format('%s: business key has no columns (skipped)', v_label);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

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

        -- grouping expression per column, plus NULL filter (UNIQUE semantics)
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
                '%s: business key not unique, %s duplicate value(s) covering %s row(s), worst: %s',
                v_label, v_groups, v_res ->> 'n_rows', v_res ->> 'worst');
        END IF;
    END LOOP;

    -- ======================================================
    -- Verdict
    -- ======================================================
    IF array_length(v_violations, 1) > 0 THEN
        RAISE EXCEPTION E'FOUND BAD DATA: schema "%", % violation(s); % table(s) and % business key(s) checked, % skipped\nChecked: schema=%, tables=%, business_keys=%, skipped=%\nViolations:\n  - %',
            v_schema,
            array_length(v_violations, 1),
            v_tables,
            v_keys_checked,
            v_skipped,
            v_schema,
            v_tables,
            v_keys_checked,
            v_skipped,
            array_to_string(v_violations, E'\n  - ');
    END IF;

    RAISE NOTICE 'Duplicate check passed: % table(s) and % business key(s) checked in schema "%"',
        v_tables, v_keys_checked, v_schema;
END
$$;
