-- ============================================================
-- Script Name : 04_lp_check_orphan_rows.sql
-- Purpose     : Validate gold-schema referential integrity.
-- Checks      :
--   1. Child and parent tables exist.
--   2. Child and parent columns exist.
--   3. Type-category mismatches are reported.
--   4. Orphan values are counted and example values reported.
--   5. NULL child values are ignored.
-- Behavior    :
--   - Type mismatches use trimmed text comparison for diagnostics.
--   - All violations are collected before raising an exception.
--   - Missing tables or columns are reported and skipped.
-- Scope       : star-schema foreign keys mirror the dbt
--               relationships tests in dbt/models/gold/schema.yml;
--               facts point at the Unknown member (-1) rather than NULL.
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema         CONSTANT TEXT := 'gold';
    v_example_limit  CONSTANT INT  := 5;     -- max distinct orphan values shown per relationship

    -- child.col -> parent.pcol   (many-to-one; one entry per foreign key)
    v_relationships  CONSTANT JSONB := '[
        {"child": "fct_shipments",       "col": "customer_key",      "parent": "dim_customers",  "pcol": "customer_key"},
        {"child": "fct_shipments",       "col": "route_key",         "parent": "dim_routes",     "pcol": "route_key"},
        {"child": "fct_shipments",       "col": "driver_key",        "parent": "dim_drivers",    "pcol": "driver_key"},
        {"child": "fct_shipments",       "col": "truck_key",         "parent": "dim_equipment",  "pcol": "equipment_key"},
        {"child": "fct_shipments",       "col": "trailer_key",       "parent": "dim_equipment",  "pcol": "equipment_key"},
        {"child": "fct_shipments",       "col": "load_date_key",     "parent": "dim_date",       "pcol": "date_key"},
        {"child": "fct_shipments",       "col": "dispatch_date_key", "parent": "dim_date",       "pcol": "date_key"},

        {"child": "fct_delivery_events", "col": "facility_key",      "parent": "dim_facilities", "pcol": "facility_key"},
        {"child": "fct_delivery_events", "col": "driver_key",        "parent": "dim_drivers",    "pcol": "driver_key"},
        {"child": "fct_delivery_events", "col": "truck_key",         "parent": "dim_equipment",  "pcol": "equipment_key"},
        {"child": "fct_delivery_events", "col": "customer_key",      "parent": "dim_customers",  "pcol": "customer_key"},
        {"child": "fct_delivery_events", "col": "scheduled_date_key","parent": "dim_date",       "pcol": "date_key"},
        {"child": "fct_delivery_events", "col": "actual_date_key",   "parent": "dim_date",       "pcol": "date_key"},

        {"child": "fct_fleet_events",    "col": "truck_key",         "parent": "dim_equipment",  "pcol": "equipment_key"},
        {"child": "fct_fleet_events",    "col": "driver_key",        "parent": "dim_drivers",    "pcol": "driver_key"},
        {"child": "fct_fleet_events",    "col": "event_date_key",    "parent": "dim_date",       "pcol": "date_key"}
    ]'::JSONB;

    -- ---------- working variables ----------
    rel             RECORD;
    v_child_tbl     TEXT;
    v_child_col     TEXT;
    v_parent_tbl    TEXT;
    v_parent_col    TEXT;
    v_label         TEXT;
    v_child_rel     TEXT;
    v_parent_rel    TEXT;
    v_child_oid     REGCLASS;
    v_parent_oid    REGCLASS;
    v_missing       TEXT[];
    v_c_found       BOOLEAN;
    v_p_found       BOOLEAN;
    v_c_base        OID;
    v_p_base        OID;
    v_c_cat         TEXT;
    v_p_cat         TEXT;
    v_c_type        TEXT;
    v_p_type        TEXT;
    v_direct        BOOLEAN;
    v_key_expr      TEXT;
    v_join_pred     TEXT;
    v_sql           TEXT;
    v_res           JSONB;
    v_n             BIGINT;
    v_checked       INT    := 0;
    v_skipped       INT    := 0;
    v_violations    TEXT[] := ARRAY[]::TEXT[];
BEGIN
    -- ======================================================
    -- DQ loop: one iteration per configured foreign key
    -- ======================================================
    FOR rel IN
        SELECT x.ord, x.j
        FROM   jsonb_array_elements(v_relationships) WITH ORDINALITY AS x(j, ord)
        ORDER  BY x.ord
    LOOP
        v_child_tbl  := rel.j ->> 'child';
        v_child_col  := rel.j ->> 'col';
        v_parent_tbl := rel.j ->> 'parent';
        v_parent_col := rel.j ->> 'pcol';
        v_label      := format('%s.%s -> %s.%s',
                               v_child_tbl, v_child_col, v_parent_tbl, v_parent_col);
        v_child_rel  := format('%I.%I', v_schema, v_child_tbl);
        v_parent_rel := format('%I.%I', v_schema, v_parent_tbl);

        -- ---- check 1: child and parent tables exist ----
        v_child_oid  := to_regclass(v_child_rel);
        v_parent_oid := to_regclass(v_parent_rel);
        v_missing    := ARRAY[]::TEXT[];

        IF v_child_oid  IS NULL THEN v_missing := v_missing || format('child table %s',  v_child_rel);  END IF;
        IF v_parent_oid IS NULL THEN v_missing := v_missing || format('parent table %s', v_parent_rel); END IF;

        IF array_length(v_missing, 1) > 0 THEN
            v_violations := v_violations || format('%s: %s not found (skipped)',
                                v_label, array_to_string(v_missing, ' and '));
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        -- ---- check 2: child and parent columns exist ----
        -- Also captures base type (domains unwrapped), type category, and display type.
        SELECT bt.oid, bt.typcategory::TEXT, format_type(a.atttypid, a.atttypmod)
        INTO   v_c_base, v_c_cat, v_c_type
        FROM   pg_attribute a
        JOIN   pg_type t  ON t.oid = a.atttypid
        JOIN   pg_type bt ON bt.oid = CASE WHEN t.typtype = 'd' THEN t.typbasetype ELSE t.oid END
        WHERE  a.attrelid = v_child_oid::OID
          AND  a.attname  = v_child_col
          AND  a.attnum   > 0
          AND  NOT a.attisdropped;
        v_c_found := FOUND;

        SELECT bt.oid, bt.typcategory::TEXT, format_type(a.atttypid, a.atttypmod)
        INTO   v_p_base, v_p_cat, v_p_type
        FROM   pg_attribute a
        JOIN   pg_type t  ON t.oid = a.atttypid
        JOIN   pg_type bt ON bt.oid = CASE WHEN t.typtype = 'd' THEN t.typbasetype ELSE t.oid END
        WHERE  a.attrelid = v_parent_oid::OID
          AND  a.attname  = v_parent_col
          AND  a.attnum   > 0
          AND  NOT a.attisdropped;
        v_p_found := FOUND;

        v_missing := ARRAY[]::TEXT[];
        IF NOT v_c_found THEN v_missing := v_missing || format('child column %s.%s',  v_child_rel,  v_child_col);  END IF;
        IF NOT v_p_found THEN v_missing := v_missing || format('parent column %s.%s', v_parent_rel, v_parent_col); END IF;

        IF array_length(v_missing, 1) > 0 THEN
            v_violations := v_violations || format('%s: %s not found (skipped)',
                                v_label, array_to_string(v_missing, ' and '));
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        -- ---- check 3: type-category mismatch ----
        IF v_c_cat <> v_p_cat THEN
            v_violations := v_violations || format(
                '%s: type-category mismatch (child %s, parent %s); compared as trimmed text',
                v_label, v_c_type, v_p_type);
        END IF;

        -- Compare natively when the types are identical or both are numeric / string / date-time
        -- (the implicit casts between those are safe); otherwise fall back to trimmed text.
        v_direct := (v_c_base = v_p_base)
                    OR (v_c_cat = v_p_cat AND v_c_cat IN ('N', 'S', 'D'));

        IF v_direct THEN
            v_join_pred := format('p.%I = ch.%I', v_parent_col, v_child_col);
        ELSE
            v_join_pred := format('btrim(p.%I::text) = btrim(ch.%I::text)', v_parent_col, v_child_col);
        END IF;
        v_key_expr := format('ch.%I::text', v_child_col);

        -- ---- checks 4 + 5: orphan rows (NULL child values ignored) ----
        v_sql := format($q$
            WITH o AS MATERIALIZED (
                SELECT %1$s AS v
                FROM   %2$s ch
                WHERE  ch.%3$I IS NOT NULL
                  AND  NOT EXISTS (SELECT 1 FROM %4$s p WHERE %5$s)
            )
            SELECT to_jsonb(q) FROM (
                SELECT (SELECT count(*) FROM o)             AS n_rows,
                       (SELECT count(DISTINCT v) FROM o)    AS n_values,
                       (SELECT string_agg(quote_literal(v), ', ' ORDER BY v)
                        FROM   (SELECT DISTINCT v FROM o ORDER BY v LIMIT %6$s) s) AS examples
            ) q
        $q$, v_key_expr, v_child_rel, v_child_col, v_parent_rel, v_join_pred, v_example_limit);

        EXECUTE v_sql INTO v_res;
        v_checked := v_checked + 1;

        v_n := (v_res ->> 'n_rows')::BIGINT;
        IF v_n > 0 THEN
            v_violations := v_violations || format(
                '%s: %s orphan row(s), %s distinct value(s), e.g. %s',
                v_label, v_n, v_res ->> 'n_values', v_res ->> 'examples');
        END IF;
    END LOOP;

    -- ======================================================
    -- Verdict
    -- ======================================================
    IF array_length(v_violations, 1) > 0 THEN
        RAISE EXCEPTION E'FOUND BAD DATA: schema "%", % violation(s); % relationship(s) checked, % skipped\nChecked: schema=%, checked=%, skipped=%\nViolations:\n  - %',
            v_schema,
            array_length(v_violations, 1),
            v_checked,
            v_skipped,
            v_schema,
            v_checked,
            v_skipped,
            array_to_string(v_violations, E'\n  - ');
    END IF;

    RAISE NOTICE 'Orphan row check passed: % relationship(s) checked in schema "%"',
        v_checked, v_schema;
END
$$;
