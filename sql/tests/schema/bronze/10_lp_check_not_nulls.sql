-- ============================================================
-- Script Name : 10_lp_check_not_nulls.sql
-- Purpose     : Validate that bronze columns declared
--               nullable: false in contracts/sources hold no
--               NULLs. Fails with a single error that lists all
--               violations.
-- Config      : v_not_null, table -> columns that must be
--               non-NULL, mirroring nullable: false in
--               contracts/sources/*.yml
-- Checks      : 1. Table exists
--               2. Column exists
--               3. No NULL values (one pass per table, all
--                  columns counted together)
-- Behavior    : NULLs are counted per column; example primary
--               key values are reported when the table has a PK.
--               Missing tables or columns are reported and
--               skipped; all violations are collected before
--               raising.
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema         CONSTANT TEXT := 'bronze';
    v_example_limit  CONSTANT INT  := 5;     -- max distinct key examples shown per column

    -- one entry per table: columns with nullable: false in the contract
    v_not_null       CONSTANT JSONB := '{
        "mongo__delivery_events": [
            "event_id", "load_id", "trip_id", "event_type", "facility_id",
            "scheduled_datetime", "actual_datetime", "detention_minutes",
            "on_time_flag", "location_city", "location_state", "loaded_at"
        ],
        "mongo__maintenance_records": [
            "maintenance_id", "truck_id", "maintenance_date", "maintenance_type",
            "odometer_reading", "labor_hours", "labor_cost", "parts_cost",
            "total_cost", "facility_location", "downtime_hours",
            "service_description", "loaded_at"
        ],
        "mongo__safety_incidents": [
            "incident_id", "trip_id", "incident_date", "incident_type",
            "location_city", "location_state", "at_fault_flag", "injury_flag",
            "vehicle_damage_cost", "cargo_damage_cost", "claim_amount",
            "preventable_flag", "description", "loaded_at"
        ],
        "mysql__customers": [
            "customer_id", "customer_name", "customer_type", "credit_terms_days",
            "primary_freight_type", "account_status", "contract_start_date",
            "annual_revenue_potential", "loaded_at"
        ],
        "mysql__drivers": [
            "driver_id", "first_name", "last_name", "hire_date", "license_number",
            "license_state", "date_of_birth", "home_terminal", "employment_status",
            "cdl_class", "years_experience", "loaded_at"
        ],
        "mysql__facilities": [
            "facility_id", "facility_name", "facility_type", "city", "state",
            "latitude", "longitude", "dock_doors", "operating_hours", "loaded_at"
        ],
        "mysql__fuel_purchases": [
            "fuel_purchase_id", "trip_id", "purchase_date", "location_city",
            "location_state", "gallons", "price_per_gallon", "total_cost",
            "fuel_card_number", "loaded_at"
        ],
        "mysql__loads": [
            "load_id", "customer_id", "route_id", "load_date", "load_type",
            "weight_lbs", "pieces", "revenue", "fuel_surcharge",
            "accessorial_charges", "load_status", "booking_type", "loaded_at"
        ],
        "mysql__routes": [
            "route_id", "origin_city", "origin_state", "destination_city",
            "destination_state", "typical_distance_miles", "base_rate_per_mile",
            "fuel_surcharge_rate", "typical_transit_days", "loaded_at"
        ],
        "mysql__trailers": [
            "trailer_id", "trailer_number", "trailer_type", "length_feet",
            "model_year", "vin", "acquisition_date", "status",
            "current_location", "loaded_at"
        ],
        "mysql__trips": [
            "trip_id", "load_id", "dispatch_date", "actual_distance_miles",
            "actual_duration_hours", "fuel_gallons_used", "average_mpg",
            "idle_time_hours", "trip_status", "loaded_at"
        ],
        "mysql__trucks": [
            "truck_id", "unit_number", "make", "model_year", "vin",
            "acquisition_date", "acquisition_mileage", "fuel_type",
            "tank_capacity_gallons", "status", "home_terminal", "loaded_at"
        ]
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
    v_exists        BOOLEAN;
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
          AND  i.indisprimary;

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
