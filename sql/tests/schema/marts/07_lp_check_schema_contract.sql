-- ============================================================
-- Script Name : 07_lp_check_schema_contract.sql
-- Purpose     : Fail if any marts table has drifted from its
--               agreed column contract. One error lists all
--               violations.
-- Checks      : 1. Expected table exists
--               2. Every expected column exists
--               3. Column type family matches the contract
--               4. No unexpected data columns
-- Families    : int, num, text, date, flag, any
--                 int  : smallint / integer / bigint (or numeric with scale 0)
--                 num  : int types, numeric, real, double precision
--                 text : text, varchar, char
--                 date : date, timestamp, timestamptz
--                 flag : boolean
--                 any  : column must exist, any type
-- Source      : data_type declarations in dbt/models/marts/schema_marts.yml
--               (contract.enforced: true)
-- Note        : marts is dbt-owned, so extra columns are drift and
--               v_forbid_extra is TRUE.
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema        CONSTANT TEXT    := 'marts';
    v_forbid_extra  CONSTANT BOOLEAN := TRUE;              -- TRUE -> check 4 is enforced
    v_meta_columns  CONSTANT TEXT[]  := ARRAY[]::TEXT[];   -- exempt from check 4

    v_contract      CONSTANT JSONB   := '{
        "mart_sales_daily": {
            "columns": {
                "mart_key": "text",
                "load_date_key": "int", "customer_key": "text", "route_key": "text",
                "load_date": "date",
                "year_number": "int", "quarter_number": "int", "month_number": "int",
                "month_name": "text", "year_month": "text",
                "iso_year_number": "int", "iso_week_number": "int",
                "day_name": "text", "is_weekend": "flag",
                "week_start_date": "date", "month_start_date": "date",
                "customer_id": "text", "customer_name": "text", "customer_type": "text",
                "credit_terms_band": "text", "primary_freight_type": "text",
                "account_status": "text", "customer_is_active": "flag",
                "route_id": "text", "lane_name": "text",
                "origin_city": "text", "origin_state": "text",
                "destination_city": "text", "destination_state": "text",
                "is_intrastate": "flag", "haul_type": "text", "typical_distance_miles": "int",
                "loads_count": "int", "cancelled_loads": "int", "delivered_loads": "int",
                "in_transit_loads": "int", "booked_loads": "int", "loads_with_unknown_charges": "int",
                "weight_lbs": "int", "pieces": "int",
                "revenue": "num", "fuel_surcharge": "num", "accessorial_charges": "num",
                "total_charges": "num", "revenue_excl_cancelled": "num", "total_charges_excl_cancelled": "num",
                "total_typical_miles": "int", "avg_revenue_per_load": "num",
                "cancellation_rate": "num", "revenue_per_typical_mile": "num",
                "source_gold_loaded_at": "date", "dim_hash": "text", "mart_loaded_at": "date"
            }
        },
        "mart_equipment_utilization_daily": {
            "columns": {
                "mart_key": "text",
                "dispatch_date_key": "int", "truck_key": "text", "trailer_key": "text",
                "dispatch_date": "date",
                "year_number": "int", "quarter_number": "int", "month_number": "int",
                "month_name": "text", "year_month": "text",
                "iso_year_number": "int", "iso_week_number": "int",
                "day_name": "text", "is_weekend": "flag",
                "week_start_date": "date", "month_start_date": "date",
                "truck_id": "text", "unit_number": "int", "truck_make": "text",
                "truck_model_year": "int", "truck_fuel_type": "text", "truck_status": "text",
                "truck_is_available": "flag", "truck_age_band": "text", "truck_home_terminal": "text",
                "trailer_id": "text", "trailer_number": "int", "trailer_type": "text",
                "trailer_length_feet": "int", "trailer_status": "text", "trailer_age_band": "text",
                "trips_count": "int", "distance_miles": "int", "duration_hours": "num",
                "fuel_gallons_used": "num", "idle_hours": "num",
                "mpg_miles": "int", "mpg_gallons": "num", "speed_miles": "int", "speed_hours": "num",
                "mpg_inconsistent_trips": "int", "fleet_mpg": "num", "avg_speed_mph": "num",
                "idle_share": "num", "avg_trip_miles": "num", "avg_trip_hours": "num",
                "source_gold_loaded_at": "date", "dim_hash": "text", "mart_loaded_at": "date"
            }
        },
        "mart_delivery_performance_daily": {
            "columns": {
                "mart_key": "text",
                "scheduled_date_key": "int", "facility_key": "text", "event_type": "text",
                "scheduled_date": "date",
                "year_number": "int", "quarter_number": "int", "month_number": "int",
                "month_name": "text", "year_month": "text",
                "iso_year_number": "int", "iso_week_number": "int",
                "day_name": "text", "is_weekend": "flag",
                "week_start_date": "date", "month_start_date": "date",
                "facility_id": "text", "facility_name": "text", "facility_type": "text",
                "facility_city": "text", "facility_state": "text", "facility_city_state": "text",
                "facility_latitude": "num", "facility_longitude": "num",
                "facility_dock_doors": "int", "facility_operating_hours": "text",
                "events_count": "int", "completed_events": "int", "open_events": "int",
                "on_time_events": "int", "late_events": "int", "on_time_known_events": "int",
                "delay_minutes_sum": "num", "delay_minutes_count": "int", "max_delay_minutes": "num",
                "detention_events": "int", "detention_minutes": "num", "detention_hours": "num",
                "on_time_rate": "num", "avg_delay_minutes": "num",
                "detention_rate": "num", "avg_detention_minutes": "num",
                "source_gold_loaded_at": "date", "dim_hash": "text", "mart_loaded_at": "date"
            }
        },
        "mart_driver_scorecard_monthly": {
            "columns": {
                "mart_key": "text", "month_key": "int", "driver_key": "text",
                "month_start_date": "date",
                "year_number": "int", "quarter_number": "int", "month_number": "int",
                "month_name": "text", "year_month": "text",
                "driver_id": "text", "driver_name": "text", "home_terminal": "text",
                "employment_status": "text", "driver_is_active": "flag", "cdl_class": "text",
                "license_state": "text", "age_band": "text", "experience_band": "text", "tenure_band": "text",
                "trips_count": "int", "distance_miles": "int", "duration_hours": "num",
                "trip_fuel_gallons": "num", "idle_hours": "num", "mpg_miles": "int", "mpg_gallons": "num",
                "delivery_events_count": "int", "on_time_events": "int", "late_events": "int",
                "on_time_known_events": "int", "delay_minutes_sum": "num", "delay_minutes_count": "int",
                "detention_events": "int", "detention_minutes": "num", "detention_hours": "num",
                "fuel_purchases_count": "int", "fuel_gallons_purchased": "num", "fuel_cost": "num",
                "fuel_cost_inconsistent_purchases": "int",
                "incidents_count": "int", "at_fault_incidents": "int", "injury_incidents": "int",
                "preventable_incidents": "int", "claims_count": "int",
                "damage_cost": "num", "claim_amount": "num",
                "fleet_mpg": "num", "on_time_rate": "num", "avg_delay_minutes": "num",
                "avg_fuel_price_per_gallon": "num", "incidents_per_million_miles": "num",
                "source_gold_loaded_at": "date", "dim_hash": "text", "mart_loaded_at": "date"
            }
        },
        "mart_customer_service_monthly": {
            "columns": {
                "mart_key": "text", "month_key": "int", "customer_key": "text",
                "month_start_date": "date",
                "year_number": "int", "quarter_number": "int", "month_number": "int",
                "month_name": "text", "year_month": "text",
                "customer_id": "text", "customer_name": "text", "customer_type": "text",
                "credit_terms_band": "text", "primary_freight_type": "text",
                "account_status": "text", "customer_is_active": "flag", "annual_revenue_potential": "num",
                "loads_count": "int", "cancelled_loads": "int", "delivered_loads": "int",
                "weight_lbs": "int", "pieces": "int",
                "revenue": "num", "fuel_surcharge": "num", "accessorial_charges": "num",
                "total_charges": "num", "revenue_excl_cancelled": "num",
                "trips_count": "int", "distance_miles": "int", "duration_hours": "num", "idle_hours": "num",
                "delivery_events_count": "int", "on_time_events": "int", "late_events": "int",
                "on_time_known_events": "int", "delay_minutes_sum": "num", "delay_minutes_count": "int",
                "detention_events": "int", "detention_minutes": "num", "detention_hours": "num",
                "on_time_rate": "num", "cancellation_rate": "num", "detention_rate": "num",
                "avg_revenue_per_load": "num", "avg_delay_minutes": "num", "revenue_per_trip_mile": "num",
                "source_gold_loaded_at": "date", "dim_hash": "text", "mart_loaded_at": "date"
            }
        },
        "mart_truck_cost_monthly": {
            "columns": {
                "mart_key": "text", "month_key": "int", "truck_key": "text",
                "month_start_date": "date",
                "year_number": "int", "quarter_number": "int", "month_number": "int",
                "month_name": "text", "year_month": "text",
                "truck_id": "text", "unit_number": "int", "truck_make": "text",
                "truck_model_year": "int", "truck_fuel_type": "text", "truck_tank_capacity_gallons": "int",
                "truck_status": "text", "truck_is_available": "flag",
                "truck_age_band": "text", "truck_home_terminal": "text",
                "trips_count": "int", "distance_miles": "int", "duration_hours": "num",
                "mpg_miles": "int", "mpg_gallons": "num",
                "fuel_purchases_count": "int", "fuel_gallons": "num", "fuel_cost": "num",
                "maintenance_orders": "int", "labour_hours": "num", "labour_cost": "num",
                "parts_cost": "num", "maintenance_cost": "num", "downtime_hours": "num",
                "max_odometer_reading": "num", "incidents_count": "int", "damage_cost": "num", "claim_amount": "num",
                "total_operating_cost": "num", "operating_cost_per_mile": "num",
                "fuel_cost_per_mile": "num", "maintenance_cost_per_mile": "num",
                "fleet_mpg": "num", "avg_fuel_price_per_gallon": "num",
                "source_gold_loaded_at": "date", "dim_hash": "text", "mart_loaded_at": "date"
            }
        },
        "assert_marts_reconcile_to_facts": {
            "columns": {
                "check_name": "text", "fact_value": "num", "mart_value": "num", "difference": "num"
            }
        }
    }'::JSONB;

    -- ---------- working variables ----------
    tc              RECORD;
    v_oid           REGCLASS;
    v_text_ok       BOOLEAN;
    v_cols          JSONB;
    v_missing       TEXT[];
    v_mismatch      TEXT[];
    v_badfam        TEXT[];
    v_extra         TEXT[];
    v_untracked     TEXT[];
    v_checked       INT    := 0;
    v_skipped       INT    := 0;
    v_violations    TEXT[] := ARRAY[]::TEXT[];
BEGIN
    -- ======================================================
    -- DQ loop: one iteration per table in the contract
    -- ======================================================
    FOR tc IN
        SELECT c.key AS table_name, c.value AS cfg
        FROM   jsonb_each(v_contract) AS c
        ORDER  BY c.key
    LOOP
        -- ---- check 1: expected table exists ----
        v_oid := to_regclass(format('%I.%I', v_schema, tc.table_name));

        IF v_oid IS NULL THEN
            v_violations := v_violations || format(
                '%s: table %I.%I not found (skipped)', tc.table_name, v_schema, tc.table_name);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        v_text_ok := COALESCE((tc.cfg ->> 'text_ok')::BOOLEAN, FALSE);
        v_cols    := tc.cfg -> 'columns';

        IF jsonb_typeof(v_cols) IS DISTINCT FROM 'object' THEN
            v_violations := v_violations || format(
                '%s: contract has no "columns" object (skipped)', tc.table_name);
            v_skipped := v_skipped + 1;
            CONTINUE;
        END IF;

        v_checked := v_checked + 1;

        -- ---- checks 2 + 3: columns exist and type family matches ----
        SELECT COALESCE(array_agg(m.col ORDER BY m.col)
                            FILTER (WHERE m.status = 'missing'),  ARRAY[]::TEXT[]),
               COALESCE(array_agg(format('%s (expected %s, found %s)', m.col, m.fam, m.type_name)
                                  ORDER BY m.col)
                            FILTER (WHERE m.status = 'mismatch'), ARRAY[]::TEXT[]),
               COALESCE(array_agg(format('%s (unknown family "%s")', m.col, m.fam)
                                  ORDER BY m.col)
                            FILTER (WHERE m.status = 'badfamily'), ARRAY[]::TEXT[])
        INTO   v_missing, v_mismatch, v_badfam
        FROM (
            SELECT e.key   AS col,
                   e.value AS fam,
                   a.type_name,
                   CASE
                       WHEN a.col IS NULL
                            THEN 'missing'
                       WHEN e.value NOT IN ('int', 'num', 'text', 'date', 'flag', 'any')
                            THEN 'badfamily'
                       WHEN e.value = 'any'
                            THEN 'ok'
                       WHEN v_text_ok
                            AND a.base_oid IN ('text'::regtype::OID, 'varchar'::regtype::OID, 'bpchar'::regtype::OID)
                            THEN 'ok'
                       WHEN e.value = 'int'
                            AND (a.base_oid IN ('int2'::regtype::OID, 'int4'::regtype::OID, 'int8'::regtype::OID)
                                 OR (a.base_oid = 'numeric'::regtype::OID
                                     AND a.atttypmod > 0
                                     AND ((a.atttypmod - 4) & 65535) = 0))
                            THEN 'ok'
                       WHEN e.value = 'num'
                            AND a.base_oid IN ('int2'::regtype::OID, 'int4'::regtype::OID, 'int8'::regtype::OID,
                                               'numeric'::regtype::OID,
                                               'float4'::regtype::OID, 'float8'::regtype::OID)
                            THEN 'ok'
                       WHEN e.value = 'text'
                            AND a.base_oid IN ('text'::regtype::OID, 'varchar'::regtype::OID, 'bpchar'::regtype::OID)
                            THEN 'ok'
                       WHEN e.value = 'date'
                            AND a.base_oid IN ('date'::regtype::OID, 'timestamp'::regtype::OID, 'timestamptz'::regtype::OID)
                            THEN 'ok'
                       WHEN e.value = 'flag'
                            AND a.base_oid = 'bool'::regtype::OID
                            THEN 'ok'
                       ELSE 'mismatch'
                   END AS status
            FROM   jsonb_each_text(v_cols) AS e
            LEFT   JOIN (
                       SELECT att.attname::TEXT AS col,
                              att.atttypmod,
                              bt.oid AS base_oid,
                              format_type(att.atttypid, att.atttypmod) AS type_name
                       FROM   pg_attribute att
                       JOIN   pg_type t  ON t.oid = att.atttypid
                       JOIN   pg_type bt ON bt.oid = CASE WHEN t.typtype = 'd'
                                                          THEN t.typbasetype ELSE t.oid END
                       WHERE  att.attrelid = v_oid::OID
                         AND  att.attnum   > 0
                         AND  NOT att.attisdropped
                   ) a ON a.col = e.key
        ) m;

        IF array_length(v_missing, 1) > 0 THEN
            v_violations := v_violations || format('%s: missing column(s): %s',
                                tc.table_name, array_to_string(v_missing, ', '));
        END IF;

        IF array_length(v_mismatch, 1) > 0 THEN
            v_violations := v_violations || format('%s: type family mismatch: %s',
                                tc.table_name, array_to_string(v_mismatch, '; '));
        END IF;

        IF array_length(v_badfam, 1) > 0 THEN
            v_violations := v_violations || format('%s: invalid contract: %s',
                                tc.table_name, array_to_string(v_badfam, '; '));
        END IF;

        -- ---- check 4: unexpected columns ----
        IF v_forbid_extra THEN
            SELECT array_agg(att.attname::TEXT ORDER BY att.attnum)
            INTO   v_extra
            FROM   pg_attribute att
            WHERE  att.attrelid = v_oid::OID
              AND  att.attnum   > 0
              AND  NOT att.attisdropped
              AND  NOT jsonb_exists(v_cols, att.attname::TEXT)
              AND  att.attname::TEXT <> ALL (v_meta_columns);

            IF array_length(v_extra, 1) > 0 THEN
                v_violations := v_violations || format('%s: unexpected column(s): %s',
                                    tc.table_name, array_to_string(v_extra, ', '));
            END IF;
        END IF;
    END LOOP;

    -- ======================================================
    -- Tables with no contract (informational, does not fail)
    -- ======================================================
    SELECT array_agg(c.relname::TEXT ORDER BY c.relname)
    INTO   v_untracked
    FROM   pg_class c
    JOIN   pg_namespace n ON n.oid = c.relnamespace
    WHERE  n.nspname = v_schema
      AND  c.relkind IN ('r', 'p')
      AND  NOT c.relispartition
      AND  NOT jsonb_exists(v_contract, c.relname::TEXT);

    IF v_untracked IS NOT NULL THEN
        RAISE NOTICE 'Tables in schema % with no contract entry: %',
            v_schema, array_to_string(v_untracked, ', ');
    END IF;

    -- ======================================================
    -- Verdict
    -- ======================================================
    IF array_length(v_violations, 1) > 0 THEN
        RAISE EXCEPTION E'FOUND BAD DATA: schema "%", % violation(s); % table(s) checked, % skipped\nChecked: schema=%, checked=%, skipped=%\nViolations:\n  - %',
            v_schema,
            array_length(v_violations, 1),
            v_checked,
            v_skipped,
            v_schema,
            v_checked,
            v_skipped,
            array_to_string(v_violations, E'\n  - ');
    END IF;

    RAISE NOTICE 'Schema contract check passed: % table(s) checked in schema "%"',
        v_checked, v_schema;
END
$$;
