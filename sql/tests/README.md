# <img src="assets/logo.svg" alt="" width="36" height="36" align="absmiddle"> sql/tests

Read-only Postgres queries and validation checks over the fleet warehouse schemas.

Each schema has its own subdirectory under `schema/`:

| Directory             | Schema      | Notes                       |
|-----------------------|-------------|-----------------------------|
| `schema/bronze/`      | `bronze`    |                             |
| `schema/silver/`      | `silver`    |                             |
| `schema/gold/`        | `gold`      |                             |
| `schema/marts/`       | `marts`     |                             |
| `schema/snapshots/`   | `snapshots` | dbt SCD2 `snap_*` tables    |
| `schema/audit/`       | `audit`     | joins to `control`          |
| `schema/control/`     | `control`   | joins to `silver`           |
| `schema/realtime/`    | `realtime`  | joins to `silver`           |

Supporting folders:

- `mocks/` — fixture data for the test suites
- `assets/` — images used in the docs

## File types

| Pattern               | What it is                                                                 |
|-----------------------|----------------------------------------------------------------------------|
| `NN_lp_check_*.sql`   | Validation check: a `DO $$` block that raises an exception on any violation |
| `NN_lp_list_*.sql`    | `SELECT` query that returns a list (change feeds, history, health, drift)   |

`NN` is a two-digit prefix that sets the run order within a directory.

## Running

Run with autocommit (psql, pg_cron or any runner) and stop on the first error:

```sh
psql -U postgres -d fleet_warehouse -v ON_ERROR_STOP=1 \
     -f sql/tests/schema/<dir>/<file>.sql
```

To run every file for one schema in order:

```sh
for f in sql/tests/schema/silver/*.sql; do
    psql -U postgres -d fleet_warehouse -v ON_ERROR_STOP=1 -f "$f" || break
done
```

> **Nothing here writes.** Queries only read, and checks only `RAISE NOTICE` or `RAISE EXCEPTION`.

### Dev and CI schemas

The schema names above are the production names. In dev and CI the pipeline uses prefixed schemas (`<schema>_<prefix>_*` and `<prefix>snapshots`, see `dbt/macros/generate_schema.sql`), so adjust the schema qualification when running against those.

## Style

- Postgres dialect, keywords in `UPPERCASE`, identifiers in `snake_case`, 4-space indent.
- Every file opens with a `-- ====` header block containing `Script Name`, `Purpose`, `Output`, `Checks` or `Note`, and `Source`.
- Comments explain what and why, not step-by-step narration. No commented-out code.

Example header:

```sql
-- ==============================================================
-- Script Name : 01_lp_check_silver_trip_keys.sql
-- Purpose     : Ensure every silver trip has a unique, non-null key.
-- Output      : NOTICE on pass; EXCEPTION listing offending keys on fail.
-- Checks      : NOT NULL, uniqueness on trip_id.
-- Source      : silver.trips
-- ==============================================================
```
