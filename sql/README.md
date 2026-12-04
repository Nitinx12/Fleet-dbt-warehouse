# <img src="../assets/logo/logo__1.svg" alt="" width="36" height="36" align="absmiddle"> sql

Plain Postgres SQL that sits beside the dbt project: database bootstrap, read-only metadata inspection and read-only schema validation.

> **No transformation logic lives here.** dbt owns every transformation. These scripts create and inspect infrastructure; they never move data.

## Layout

| Path        | Purpose                                                                                                                                   |
|-------------|-------------------------------------------------------------------------------------------------------------------------------------------|
| `scripts/`  | Ordered bootstrap, applied once with `psql`. Creates the warehouse database, layer schemas, audit and control tables, triggers, streaming tables and dashboard views. |
| `metadata/` | Read-only inspection queries (`01_list_*` … `10_list_*`): tables, columns, schemas, constraints, indexes, views, sequences, sizes, extensions. Safe to run at any time. |
| `tests/`    | Read-only validation: `lp_check_*` data-quality checks and `lp_list_*` queries per schema, plus fixtures in `mocks/`. See [tests/README.md](tests/README.md). |
| `assets/`   | Images used in the docs.                                                                                                                  |

## How it fits together

`scripts/` runs **first**, before any data lands, and creates the schemas everything else reads and writes:

```text
sql/scripts (psql bootstrap)
   ├─ bronze      raw source data                         written by dlt
   ├─ silver      cleaned and joined                      written by dbt (fleet)
   ├─ gold        business marts → synced to Databricks   written by dbt (fleet); Databricks copy is read-only
   ├─ snapshots   SCD2 snap_* history                     written by dbt
   ├─ marts       BI marts → synced                       written by dbt (fleet)
   ├─ audit       append-only run, quality, error history written by control.*, utils/audit.py, Airflow
   ├─ control     pipeline registry, batches, watermarks  written by control.*, Airflow
   └─ realtime    streaming speed layer (disposable)      written by the streaming job
```

| Who               | Writes to                                    |
|-------------------|----------------------------------------------|
| dlt               | `bronze`                                     |
| dbt (`make dbt-*`)| `silver`, `gold`, `marts`, `snapshots`       |
| sync              | Databricks `gold` (read-only copy)           |
| Airflow           | orchestrates runs and records them in `audit` / `control` |
| streaming job     | `realtime`                                   |
| `metadata/`, `tests/` | nothing — read only                      |

- **`audit` and `control`** are written through the `control.*` SQL functions, `utils/audit.py` and Airflow tasks. Triggers from `scripts/07` enforce append-only and resolution rules. The `audit.v_*` and `control.v_*` views are read models for operators.
- **`realtime`** (`scripts/08`) holds the raw event buffer, facility service windows and detention alerts. Registered streams live in `control.stream`; their health in `audit.stream_health`.
- **`contracts/`** (repo root) versions the boundaries between layers; `make contracts-check` reports drift.

## Bootstrap order

`make db-init CONFIRM=yes` applies `scripts/01` to `scripts/10` in order:

| #     | Script                              | Creates                                                         |
|-------|-------------------------------------|-----------------------------------------------------------------|
| 01    | `01_init_schema.sql`                | database and the `bronze`, `silver`, `gold`, `marts`, `audit`, `control` schemas |
| 02    | `02_audit_tables.sql`               | `audit.*` tables and append-only triggers                       |
| 03    | `03_control_pipeline_registry.sql`  | `control.pipeline`, `control.source_table`                      |
| 04    | `04_control_batch_tracking.sql`     | `control.batch`, `control.v_batch_current`                      |
| 05    | `05_control_watermarks.sql`         | `control.watermark`, `control.watermark_history`, `v_watermark_*` |
| 06    | `06_audit_relationships.sql`        | foreign keys across `audit` and `control`                       |
| 07    | `07_pipeline_event_triggers.sql`    | event and trigger wiring (`audit.pipeline_run_log` …)           |
| 08    | `08_streaming.sql`                  | `realtime` schema and `control.stream`                          |
| 09–10 | `09_dashboard_views.sql`, `10_dashboard_views.sql` | `dashboard_ro` role and `audit.v_*` views        |

**Order matters:** `06` adds foreign keys to tables from `02`–`05`, and `07` depends on both.

In CI, `make CONFIRM=yes db-init-audit` skips `01`, creates `audit` and `control`, applies `02`–`10` and seeds the `fleet_daily` pipeline.

> This is bootstrap, not migration. Later edits to these scripts are applied manually.

## Running anything here

Requires the `psql` client, pointed at `fleet_warehouse`. SQL files run with `ON_ERROR_STOP=1`; `.sh` wrappers use `set -euo pipefail`.

```sh
psql -U postgres -d fleet_warehouse -v ON_ERROR_STOP=1 \
     -f sql/metadata/01_list_all_tables.sql

psql -U postgres -d fleet_warehouse -v ON_ERROR_STOP=1 \
     -f sql/tests/schema/snapshots/01_lp_list_snap_customers_updates_deletes.sql
```

### Dev and CI schemas

Schema names above are the production names. In dev and CI the pipeline uses prefixed schemas (`<schema>_<prefix>_*` and `<prefix>snapshots`, see `dbt/macros/generate_schema.sql`), so adjust the schema qualification when running against those.
