-- Read-only API role: SELECT on the truck-cost mart and batch summary view only.
-- Run on a local/disposable database first. No password is set here: grant this
-- NOLOGIN role to the API's login role after setting that login's password out of band.
-- Usage: psql -v marts_schema=<FLEET_MARTS_SCHEMA> -f sql/scripts/12_fleet_api_ro_role.sql

\if :{?marts_schema}
\else
\set marts_schema marts
\endif

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fleet_api_ro') THEN
        CREATE ROLE fleet_api_ro NOLOGIN;
    END IF;
END
$$;

SELECT format('GRANT CONNECT ON DATABASE %I TO fleet_api_ro', current_database()) \gexec
SELECT format('GRANT USAGE ON SCHEMA %I TO fleet_api_ro', :'marts_schema') WHERE :'marts_schema' <> '' \gexec
SELECT format('GRANT SELECT ON %I.mart_truck_cost_monthly TO fleet_api_ro', :'marts_schema') \gexec
GRANT USAGE ON SCHEMA audit TO fleet_api_ro;
GRANT SELECT ON audit.v_batch_summary TO fleet_api_ro;
-- REVOKE ALL ON ALL TABLES IN SCHEMA bronze, silver, gold FROM fleet_api_ro; -- never granted
