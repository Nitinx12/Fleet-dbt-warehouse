-- Read-only API role: SELECT on the truck-cost mart and batch summary view only.
-- Run on a local/disposable database first. No password is set here: grant this
-- NOLOGIN role to the API's login role after setting that login's password out of band.
-- Respects app.marts_schema (SET app.marts_schema = '...') and defaults to 'marts'.

DO $$
DECLARE
    marts_schema text := COALESCE(NULLIF(current_setting('app.marts_schema', true), ''), 'marts');
    db_name text := current_database();
    mart regclass;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fleet_api_ro') THEN
        CREATE ROLE fleet_api_ro NOLOGIN;
    END IF;

    EXECUTE format('GRANT CONNECT ON DATABASE %I TO fleet_api_ro', db_name);

    IF EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name = marts_schema) THEN
        EXECUTE format('GRANT USAGE ON SCHEMA %I TO fleet_api_ro', marts_schema);
    END IF;

    mart := to_regclass(format('%I.mart_truck_cost_monthly', marts_schema));
    IF mart IS NOT NULL THEN
        EXECUTE format('GRANT SELECT ON TABLE %s TO fleet_api_ro', mart);
    END IF;
END
$$;

GRANT USAGE ON SCHEMA audit TO fleet_api_ro;

DO $$
BEGIN
    IF to_regclass('audit.v_batch_summary') IS NOT NULL THEN
        GRANT SELECT ON audit.v_batch_summary TO fleet_api_ro;
    END IF;
END
$$;
-- REVOKE ALL ON ALL TABLES IN SCHEMA bronze, silver, gold FROM fleet_api_ro; -- never granted
