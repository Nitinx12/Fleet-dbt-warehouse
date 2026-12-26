-- ============================================================
-- Script Name : 07_lp_check_schema_contract.sql
-- Purpose     : Fail if any silver table has drifted from its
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
-- Source      : data_type declarations in dbt/models/silver/schema.yml
-- Note        : silver is dbt-owned, so extra columns are drift and
--               v_forbid_extra is TRUE.
-- Note        : Run with autocommit (psql, pg_cron, or the runner).
-- ============================================================

DO $$
DECLARE
    -- ---------- configuration ----------
    v_schema        CONSTANT TEXT    := 'silver';
    v_forbid_extra  CONSTANT BOOLEAN := TRUE;              -- TRUE -> check 4 is enforced
    v_meta_columns  CONSTANT TEXT[]  := ARRAY[]::TEXT[];   -- exempt from check 4

    v_contract      CONSTANT JSONB   := '{
        "customers": {
            "columns": {
                "customer_id": "text", "customer_name": "text", "customer_type": "text",
                "credit_terms_days": "int", "primary_freight_type": "text",
                "account_status": "text", "contract_start_date": "date",
                "annual_revenue_potential": "num",
                "_ingested_at": "date", "silver_loaded_at": "date"
            }
        },
        "delivery_events": {
            "columns": {
                "event_id": "text", "load_id": "text", "trip_id": "text",
                "facility_id": "text", "event_type": "text",
                "scheduled_datetime": "date", "actual_datetime": "date",
                "delay_minutes": "num", "detention_minutes": "num",
                "detention_hours": "num", "on_time_flag": "flag",
                "location_city": "text", "location_state": "text",
                "loaded_at": "date", "_ingested_at": "date", "silver_loaded_at": "date"
            }
        },
        "drivers": {
            "columns": {
                "driver_id": "text", "first_name": "text", "last_name": "text",
                "full_name": "text", "hire_date": "date", "termination_date": "date",
                "license_number_hash": "text", "license_state": "text",
                "age_years": "int", "age_band": "text", "is_hire_date_consistent": "flag", "home_terminal": "text",
                "employment_status": "text", "is_active": "flag",
                "is_employment_consistent": "flag", "cdl_class": "text",
                "years_experience": "num", "tenure_years": "num",
                "loaded_at": "date", "_ingested_at": "date", "silver_loaded_at": "date"
            }
        },
        "facilities": {
            "columns": {
                "facility_id": "text", "facility_name": "text", "facility_type": "text",
                "city": "text", "state": "text", "latitude": "num", "longitude": "num",
                "dock_doors": "int", "operating_hours": "text",
                "loaded_at": "date", "_ingested_at": "date", "silver_loaded_at": "date"
            }
        },
        "fuel_purchases": {
            "columns": {
                "fuel_purchase_id": "text", "trip_id": "text", "truck_id": "text",
                "driver_id": "text", "purchase_date": "date",
                "location_city": "text", "location_state": "text",
                "gallons": "num", "price_per_gallon": "num", "total_cost": "num",
                "calculated_total_cost": "num", "is_total_cost_consistent": "flag",
                "fuel_card_masked": "text",
                "loaded_at": "date", "_ingested_at": "date", "silver_loaded_at": "date"
            }
        },
        "loads": {
            "columns": {
                "load_id": "text", "customer_id": "text", "route_id": "text",
                "load_date": "date", "load_type": "text",
                "weight_lbs": "int", "pieces": "int",
                "revenue": "num", "fuel_surcharge": "num",
                "accessorial_charges": "num", "total_charges": "num",
                "load_status": "text", "booking_type": "text",
                "loaded_at": "date", "_ingested_at": "date", "silver_loaded_at": "date"
            }
        },
        "maintenance_records": {
            "columns": {
                "maintenance_id": "text", "truck_id": "text",
                "maintenance_date": "date", "maintenance_type": "text",
                "odometer_reading": "num", "labour_hours": "num",
                "labour_cost": "num", "parts_cost": "num", "total_cost": "num",
                "calculated_total_cost": "num", "is_total_cost_consistent": "flag",
                "labour_cost_per_hour": "num", "facility_location": "text",
                "downtime_hours": "num", "service_description": "text",
                "loaded_at": "date", "_ingested_at": "date", "silver_loaded_at": "date"
            }
        },
        "routes": {
            "columns": {
                "route_id": "text", "origin_city": "text", "origin_state": "text",
                "destination_city": "text", "destination_state": "text",
                "typical_distance_miles": "int", "base_rate_per_mile": "num",
                "fuel_surcharge_rate": "num", "typical_transit_days": "int",
                "base_lane_revenue": "num",
                "loaded_at": "date", "_ingested_at": "date", "silver_loaded_at": "date"
            }
        },
        "safety_incidents": {
            "columns": {
                "incident_id": "text", "trip_id": "text", "truck_id": "text",
                "driver_id": "text", "incident_date": "date", "incident_type": "text",
                "location_city": "text", "location_state": "text",
                "at_fault_flag": "flag", "injury_flag": "flag",
                "vehicle_damage_cost": "num", "cargo_damage_cost": "num",
                "total_damage_cost": "num", "claim_amount": "num",
                "has_claim": "flag", "preventable_flag": "flag",
                "description": "text",
                "loaded_at": "date", "_ingested_at": "date", "silver_loaded_at": "date"
            }
        },
        "trailers": {
            "columns": {
                "trailer_id": "text", "trailer_number": "int", "trailer_type": "text",
                "length_feet": "int", "model_year": "int", "vin": "text",
                "acquisition_date": "date", "status": "text",
                "is_available": "flag", "age_years": "int",
                "current_location": "text",
                "loaded_at": "date", "_ingested_at": "date", "silver_loaded_at": "date"
            }
        },
        "trips": {
            "columns": {
                "trip_id": "text", "load_id": "text", "driver_id": "text",
                "truck_id": "text", "trailer_id": "text", "dispatch_date": "date",
                "actual_distance_miles": "int", "actual_duration_hours": "num",
                "fuel_gallons_used": "num", "average_mpg": "num",
                "idle_time_hours": "num", "calculated_mpg": "num",
                "is_mpg_consistent": "flag", "idle_share_of_duration": "num",
                "trip_status": "text",
                "loaded_at": "date", "_ingested_at": "date", "silver_loaded_at": "date"
            }
        },
        "trucks": {
            "columns": {
                "truck_id": "text", "unit_number": "int", "make": "text",
                "model_year": "int", "vin": "text", "acquisition_date": "date",
                "acquisition_mileage": "int", "fuel_type": "text",
                "tank_capacity_gallons": "int", "status": "text",
                "is_available": "flag", "age_years": "int", "home_terminal": "text",
                "loaded_at": "date", "_ingested_at": "date", "silver_loaded_at": "date"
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
