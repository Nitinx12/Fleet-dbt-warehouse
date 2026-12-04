-- ============================================================
-- Script Name : 01_lp_check_marts_tables.sql
-- Purpose     : Verify every table in the marts schema exists
--               and holds data. Fails with a single error that
--               lists all violations.
-- Checks      : 1. Table exists (read from marts)
--               2. Table is not empty
-- Note        : assert_marts_reconcile_to_facts is a reconciliation
--               output; it is empty when every check passes and is
--               exempt from the not-empty check
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema         CONSTANT TEXT   := 'marts';
    v_exempt_tables  CONSTANT TEXT[] := ARRAY['assert_marts_reconcile_to_facts'];

    -- ---------- working variables ----------
    r                RECORD;
    v_row_count      BIGINT;
    v_checked        INT    := 0;
    v_empty          INT    := 0;
    v_violations     TEXT[] := ARRAY[]::TEXT[];
BEGIN
    -- ======================================================
    -- DQ loop: one iteration per base table in the schema
    -- ======================================================
    FOR r IN
        SELECT table_name
        FROM   information_schema.tables
        WHERE  table_schema = v_schema
          AND  table_type = 'BASE TABLE'
          AND  table_name <> ALL (v_exempt_tables)
        ORDER  BY table_name
    LOOP
        v_checked := v_checked + 1;

        EXECUTE format('SELECT count(*) FROM %I.%I', v_schema, r.table_name)
        INTO   v_row_count;

        RAISE NOTICE 'Table %.%: % row(s)', v_schema, r.table_name, v_row_count;

        IF v_row_count = 0 THEN
            v_empty := v_empty + 1;
            v_violations := v_violations || format('%s.%s: 0 row(s)', v_schema, r.table_name);
        END IF;
    END LOOP;

    -- ======================================================
    -- Verdict
    -- ======================================================
    IF array_length(v_violations, 1) > 0 THEN
        RAISE EXCEPTION E'FOUND BAD DATA: schema "%", % empty table(s); % table(s) checked\nChecked: schema=%, checked=%\nViolations:\n  - %',
            v_schema,
            v_empty,
            v_checked,
            v_schema,
            v_checked,
            array_to_string(v_violations, E'\n  - ');
    END IF;

    RAISE NOTICE 'Marts table check passed: % table(s) checked in schema "%"',
        v_checked, v_schema;
END
$$;
