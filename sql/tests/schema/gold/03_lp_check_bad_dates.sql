-- ============================================================
-- Script Name : 03_lp_check_bad_dates.sql
-- Purpose     : Validate date/timestamp columns on every table in
--               the gold schema. Fails with a single error that
--               lists all violations.
-- Columns     : Checked if the type is date/timestamp/timestamptz,
--               OR the name matches v_name_pattern
--               (e.g. *_date, *_at, *_dt, dob)
-- Checks      : 1. Column has a real date/timestamp type
--               2. Text columns: no blank strings
--               3. Text columns: every value is a valid ISO date
--                  (catches 2026-02-30, 2026-13-01, 'N/A', 17/10/2026)
--               4. No infinity / -infinity values
--               5. No dates before v_min_date
--               6. No dates on/after v_max_date
--               7. No future dates, except columns where the future
--                  is legitimate (expiry, due, maturity, ...)
-- Note        : dim_date is exempt: it materializes a calendar to
--               gold_date_end (future dates) plus an Unknown member
-- Performance : one scan per column, values parsed once per row,
--               parser has no EXCEPTION block (no subtransactions)
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema              CONSTANT TEXT   := 'gold';
    v_exempt_tables       CONSTANT TEXT[] := ARRAY['dim_date'];
    -- 'table.column' entries to skip entirely, e.g. ARRAY['trips.legacy_ts']
    v_exempt_columns      CONSTANT TEXT[] := ARRAY[]::TEXT[];

    -- name-based detection (case-insensitive regex): *_date, *_at, *_dt, dob
    v_name_pattern        CONSTANT TEXT   := '(_date|_at|_dt)$|^dob$';

    -- plausible range: v_min_date <= value < v_max_date
    v_min_date            CONSTANT DATE   := DATE '1900-01-01';
    v_max_date            CONSTANT DATE   := DATE '2100-01-01';

    -- columns where a future value is legitimate (name tokens, case-insensitive regex)
    v_future_ok_pattern   CONSTANT TEXT   :=
        '(^|_)(expir[a-z]*|due|maturity|valid_until|valid_to|renewal|scheduled|planned|eta|next|deadline)(_|$)';

    -- ISO 8601: YYYY-MM-DD, optionally followed by [ T]HH:MM[:SS[.fff]][Z|+HH[:MM]]
    -- (calendar validity of the day is checked arithmetically below)
    v_iso_regex           CONSTANT TEXT   :=
        '^[0-9]{4}-[0-9]{2}-[0-9]{2}([ T]([01][0-9]|2[0-3]):[0-5][0-9](:[0-5][0-9]([.][0-9]+)?)?(Z|[+-](0[0-9]|1[0-4])(:?[0-5][0-9])?)?)?$';
    v_inf_regex           CONSTANT TEXT   := '^-?infinity$';

    -- ---------- working variables ----------
    r               RECORD;
    v_label         TEXT;
    v_future_ok     BOOLEAN;
    v_future_pred   TEXT;
    v_inner         TEXT;
    v_sql           TEXT;
    v_res           JSONB;
    v_n             BIGINT;
    v_violations    TEXT[] := ARRAY[]::TEXT[];
    v_cols_seen     INT    := 0;
    v_min_txt       TEXT   := to_char(v_min_date, 'YYYY-MM-DD');
    v_max_txt       TEXT   := to_char(v_max_date, 'YYYY-MM-DD');
BEGIN
    -- ======================================================
    -- DQ loop: one iteration per candidate date column
    -- ======================================================
    FOR r IN
        SELECT c.relname::TEXT AS table_name,
               a.attname::TEXT AS col_name,
               format_type(a.atttypid, a.atttypmod) AS type_name,
               CASE
                   WHEN b.base_oid IN ('date'::regtype::oid,
                                       'timestamp'::regtype::oid,
                                       'timestamptz'::regtype::oid) THEN 'native'
                   WHEN b.base_oid IN ('text'::regtype::oid,
                                       'varchar'::regtype::oid,
                                       'bpchar'::regtype::oid)      THEN 'text'
                   ELSE 'other'
               END AS kind
        FROM   pg_class c
        JOIN   pg_namespace n ON n.oid = c.relnamespace
        JOIN   pg_attribute a ON a.attrelid = c.oid
                             AND a.attnum > 0
                             AND NOT a.attisdropped
        JOIN   pg_type t      ON t.oid = a.atttypid
        CROSS  JOIN LATERAL (
                   SELECT CASE WHEN t.typtype = 'd' THEN t.typbasetype
                               ELSE a.atttypid END AS base_oid
               ) b
        WHERE  n.nspname = v_schema
          AND  c.relkind IN ('r', 'p')
          AND  NOT c.relispartition
          AND  c.relname <> ALL (v_exempt_tables)
          AND  (c.relname || '.' || a.attname) <> ALL (v_exempt_columns)
          AND  (   b.base_oid IN ('date'::regtype::oid,
                                  'timestamp'::regtype::oid,
                                  'timestamptz'::regtype::oid)
                OR a.attname ~* v_name_pattern)
        ORDER  BY c.relname, a.attnum
    LOOP
        v_cols_seen := v_cols_seen + 1;
        v_label     := format('%I.%I.%I', v_schema, r.table_name, r.col_name);

        -- ---- check 1: real date/timestamp type ----
        IF r.kind <> 'native' THEN
            v_violations := v_violations || format(
                '%s: type is %s, expected date/timestamp/timestamptz',
                v_label, r.type_name);

            IF r.kind = 'other' THEN
                CONTINUE;   -- no meaningful value checks for non-text, non-date types
            END IF;
        END IF;

        v_future_ok   := r.col_name ~* v_future_ok_pattern;
        v_future_pred := CASE WHEN v_future_ok THEN 'false'
                              ELSE 'd > current_date' END;

        -- ---- build the per-row "inner" query: yields v, is_blank, is_bad, is_inf, d ----
        IF r.kind = 'native' THEN
            v_inner := format($q$
                SELECT NULL::text                 AS v,
                       false                      AS is_blank,
                       false                      AS is_bad,
                       NOT isfinite(%1$I)         AS is_inf,
                       CASE WHEN isfinite(%1$I) THEN %1$I::date END AS d
                FROM   %2$I.%3$I
            $q$, r.col_name, v_schema, r.table_name);
        ELSE
            -- Text column: parse once per row, no EXCEPTION block.
            --   s0: trim            s1: regex + split y/m/dd
            --   s2: calendar check  s3: make_date only when valid
            v_inner := format($q$
                SELECT v,
                       (v = '')                                AS is_blank,
                       (v <> '' AND v !~* %1$L AND d IS NULL)  AS is_bad,
                       (v ~* %1$L)                             AS is_inf,
                       d
                FROM (
                    SELECT v, CASE WHEN valid THEN make_date(y, m, dd) END AS d
                    FROM (
                        SELECT v, y, m, dd,
                               (fmt AND y >= 1 AND m BETWEEN 1 AND 12 AND dd >= 1
                                AND dd <= CASE m
                                    WHEN 2  THEN 28 + (mod(y, 4) = 0
                                                       AND (mod(y, 100) <> 0 OR mod(y, 400) = 0))::int
                                    WHEN 4  THEN 30
                                    WHEN 6  THEN 30
                                    WHEN 9  THEN 30
                                    WHEN 11 THEN 30
                                    ELSE 31 END) AS valid
                        FROM (
                            SELECT v,
                                   (v ~ %2$L) AS fmt,
                                   CASE WHEN v ~ %2$L THEN substr(v, 1, 4)::int END AS y,
                                   CASE WHEN v ~ %2$L THEN substr(v, 6, 2)::int END AS m,
                                   CASE WHEN v ~ %2$L THEN substr(v, 9, 2)::int END AS dd
                            FROM (SELECT btrim(%3$I::text) AS v
                                  FROM   %4$I.%5$I) s0
                        ) s1
                    ) s2
                ) s3
            $q$, v_inf_regex, v_iso_regex, r.col_name, v_schema, r.table_name);
        END IF;

        -- ---- one scan per column: all counts + examples in a single pass ----
        v_sql := format($q$
            SELECT to_jsonb(q) FROM (
                SELECT
                    count(*) FILTER (WHERE is_blank)                    AS n_blank,
                    count(*) FILTER (WHERE is_bad)                      AS n_invalid,
                    count(*) FILTER (WHERE is_inf)                      AS n_inf,
                    count(*) FILTER (WHERE d <  %1$L::date)             AS n_min,
                    count(*) FILTER (WHERE d >= %2$L::date)             AS n_max,
                    count(*) FILTER (WHERE %3$s)                        AS n_future,
                    min(v)   FILTER (WHERE is_bad)                      AS bad_lo,
                    max(v)   FILTER (WHERE is_bad)                      AS bad_hi,
                    (min(d)  FILTER (WHERE d <  %1$L::date))::text      AS earliest,
                    (max(d)  FILTER (WHERE d >= %2$L::date))::text      AS latest_max,
                    (max(d)  FILTER (WHERE %3$s))::text                 AS latest_future
                FROM (%4$s) x
            ) q
        $q$, v_min_txt, v_max_txt, v_future_pred, v_inner);

        EXECUTE v_sql INTO v_res;

        -- ---- check 2: blank strings (text only) ----
        v_n := (v_res->>'n_blank')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s blank string value(s)', v_label, v_n);
        END IF;

        -- ---- check 3: invalid ISO dates (text only) ----
        v_n := (v_res->>'n_invalid')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s invalid ISO date value(s), e.g. %s%s',
                v_label, v_n,
                quote_literal(v_res->>'bad_lo'),
                CASE WHEN v_res->>'bad_hi' IS DISTINCT FROM v_res->>'bad_lo'
                     THEN ', ' || quote_literal(v_res->>'bad_hi') ELSE '' END);
        END IF;

        -- ---- check 4: infinity / -infinity ----
        v_n := (v_res->>'n_inf')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s infinity / -infinity value(s)', v_label, v_n);
        END IF;

        -- ---- check 5: before v_min_date ----
        v_n := (v_res->>'n_min')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s value(s) before %s (earliest: %s)',
                v_label, v_n, v_min_txt, v_res->>'earliest');
        END IF;

        -- ---- check 6: on/after v_max_date ----
        v_n := (v_res->>'n_max')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s value(s) on/after %s (latest: %s)',
                v_label, v_n, v_max_txt, v_res->>'latest_max');
        END IF;

        -- ---- check 7: future dates (skipped for future-ok columns) ----
        v_n := (v_res->>'n_future')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s future date value(s) (latest: %s)',
                v_label, v_n, v_res->>'latest_future');
        END IF;
    END LOOP;

    -- ======================================================
    -- Verdict
    -- ======================================================
    IF array_length(v_violations, 1) > 0 THEN
        RAISE EXCEPTION E'FOUND BAD DATA: schema "%", % violation(s); % column(s) checked\nChecked: schema=%, checked=%, min_date=%, max_date=%\nViolations:\n  - %',
            v_schema,
            array_length(v_violations, 1),
            v_cols_seen,
            v_schema,
            v_cols_seen,
            v_min_txt,
            v_max_txt,
            array_to_string(v_violations, E'\n  - ');
    END IF;

    RAISE NOTICE 'Date check passed: % column(s) checked in schema "%"',
        v_cols_seen, v_schema;
END
$$;
