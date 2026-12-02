# Source Generator

Acts like a live source system: it inserts, updates and deletes rows in the **MySQL** and **MongoDB** source databases, then the normal pipeline runs (`make ingest`, `make dbt-build ENV=dev`) so we can check that every change reaches bronze, silver and gold. Each run writes a **manifest** of exactly what it changed. A separate read-only **verify** tool compares the manifest against bronze, silver, gold and the audit/control tables and prints `PASS`/`FAIL` per check, with **pipeline findings** kept separate from **generator problems**.

> **Writes to source databases. Local or dev only.** Never point it at production. The generator **refuses to run** unless `GEN_ALLOW_WRITE=1` **and** every host (MySQL, MongoDB, and any Postgres host) is in `GEN_ALLOWED_HOSTS`. `GEN_ALLOW_WRITE` ships as `0`. `GEN_MAX_DELETE_PCT` caps deletes; larger deletes need `bulk_delete` + `--allow-bulk-delete`. **`publish-marts` is never run and is never added to any `sim-*` target** (Databricks needs human approval; see `AGENTS.md`). No new dependencies; no real PII (generated sensitive values are obviously fake).

## What is built (and tested)

`make lint-fast`, `make py-test`, `make docs-check`, `make contracts-check` pass. Generator **unit** tests (`unit`, no DB) and **integration** tests (`integration`, throwaway DB; skipped unless `GEN_RUN_INTEGRATION=1`) live under `generators/tests/`. End-to-end `sim-cycle` is wired; see "Running a cycle".

| Part | State |
|---|---|
| `gen.py` | CLI `--scenario/--seed/--scale`, `--allow-bulk-delete`, `--dry-run`, `--backup`, `GEN_DEFAULT_SEED`/`GEN_DEFAULT_SCALE` fallback; order parse→settings→guards→(backup)→scenario→manifest→summary; prints resolved non-secret hosts; **non-zero exit on failure**. |
| `config/settings.py` | all `GEN_*` + reused `MYSQL_*`/`MONGO_*`/`PG_*`; `SCALES={small,normal,large}`; validation `Missing required environment variables` / `must be one of` / `must be an integer`; `.env` loaded no-override. |
| `config/guards.py` | `GEN_ALLOW_WRITE=1`, host allow-list every system, `GEN_MAX_DELETE_PCT`, `bulk_delete` flag; **guards before any write connection**; exact messages below. |
| `connections/` | `mysql.py`/`mongo.py` write, **guarded**; `pg.py` **read-only** (verify only); parameterized only; no credentials logged. |
| `core/` | `rng` (seeded `random.Random`), `ids` (next-from-MAX, real format), `dates` (`max(MAX(cursor), watermark)+1 day`, only `late_arriving` backwards), `names`, `fake_values`, `changes`; **no DB**. |
| `sources/mysql/*`, `sources/mongo/*` | one module per table; `insert`/`update`/`delete`→change records; contract-valid; real references; `Decimal` money; **Mongo strings**; fake PII; `loaded_at`. |
| `scenarios/` | `base` + `daily` + `late_arriving` + `bad_data` + `bulk_delete`; volumes from `--scale` + `GEN_*`; returns a **plan** (testable w/o DB) then executes through `sources/` (inserts in FK order, so a partial failure never orphans a source row); never writes SQL itself. |
| `manifest/` | `models.py`+`writer.py` `out/manifests/<run_id>.json`; every key inserted/updated/deleted per table; run metadata (id,scenario,seed,scale,timestamps,hosts w/o credentials,watermarks+`MAX(id)` before); **written even on partial failure**. |
| `backup/` | `dump.py`/`restore.py`; MySQL+Mongo→`out/backups/`; **no new deps**; **restore guarded like writes**; prints targets. |
| `verify/` | read-only `run.py bronze.py silver.py gold.py audit.py control.py report.py`; `connections/pg.py`; `PASS`/`FAIL`+`FINDING`; `--manifest` default latest; **never writes except own `out/reports/`**; non-zero on FAIL; **encodes real pipeline behavior** + two categories. |
| `make sim-*` | `sim-cycle`, `sim-generate`, `sim-verify`; **no `publish-marts`.** |
| naming | package `generators`; **`scenarios/`** (was `secenarios/`, renamed); verify reads `connections/pg.py`; change records `core/changes.py`; no `__init__.py` (namespace packages). |

### Money, PII, safety
- Money `Decimal`, never `float`; UTC timestamps; `loaded_at`.
- **No real PII.** Generated `drivers.license_number`, `first_name/last_name`, `date_of_birth`, `fuel_purchases.fuel_card_number`, `trucks/trailers.vin`, `safety_incidents.description` are obviously fake; `license_number` raw stops at staging (hashed downstream); `fuel_card_number` masked; `safety_incidents.description` bronze-only; `contains_pii` rules in `AGENTS.md` honored; **no PII-tagged column in synced marts**; `publish-marts` not run.
- No `.env` modified; `GEN_ALLOW_WRITE=1` passed inline for dev runs; **no secrets in output/manifests/reports**.

### Environment variables (repo-root `.env.example`; no second env file)
`GEN_ALLOW_WRITE` (ship `0`; must be `1`), `GEN_ALLOWED_HOSTS`, `GEN_MAX_DELETE_PCT`, `GEN_DEFAULT_SCALE`, `GEN_DEFAULT_SEED`, `GEN_LOADS_SMALL/NORMAL/LARGE`, `GEN_CUSTOMERS_NEW/UPDATED/DELETED`, `GEN_MAINTENANCE_NEW/UPDATED/DELETED`, `GEN_LOAD_STATUS_CHANGE_PCT`, plus `MYSQL_HOST/PORT/USER/PASSWORD/DATABASE/MYSQL_SERVER_TZ/MYSQL_SSL_MODE`, `MONGO_URI`, `MONGO_DB_NAME`, `PG_HOST/PORT/USER/PASSWORD/DBNAME`. There is **no `generators/env.generator.example`.**

## What each change does in the pipeline
Verified from `scripts/ingestion.py`, `contracts/sources/*.yml`, `control.*`, `utils.audit`, and silver/gold (see `docs/`); `make ingest`; `make dbt-build ENV=dev`.

| Change in source | Full-replace tables | Incremental tables |
|---|---|---|
| Insert | Picked up in bronze + silver + gold | Picked up **only if cursor after watermark** |
| Update | Picked up in bronze + silver + gold | **Missed unless cursor also moves** (expected pipeline behavior) |
| Delete | Removed from bronze; **silver + gold keep the row** | **Never detected** |

- **Watermark**: `control.get_watermark` lower bound **strict `>`**, **`<= MAX(cursor)`** upper; moved **only after bronze write + reconciliation**; forward-only; regressions rejected. 
- **`lookback_days: 14` in contracts is NOT read** by `scripts/ingestion.py`; rows dated **on** the watermark day are skipped. The generator floors each new cursor at the control watermark (`max(MAX(cursor), watermark)+1 day`), so new rows stay strictly after the watermark even when the source was restored below it.
- **FULL** = `DELETE`+re-insert, watermarks ignored; **INCREMENTAL** = `ON CONFLICT (pk) DO UPDATE`.
- Silver incremental `delete+insert`, reprocess `_ingested_at` window; invalid values become NULL/`Unknown`, `not_null`/`accepted_values` tests can fail; **deleted keys not removed from silver**.
- Gold dims SCD1 `materialized table`, Unknown `-1`, `dim_customers`/`dim_drivers`/`dim_equipment`/`dim_facilities`/`dim_routes`/`dim_date`; facts `fct_delivery_events`/`fct_fleet_events`/`fct_shipments` incremental; **deleted keys not removed from facts**.
- **Audit/control**: `audit.task_run_log` `ingest_<table>` `SUCCEEDED`; `audit.reconciliation_results` `MATCH` iff `source_row_count==target`; `control.batch` `SUCCEEDED`; `audit.pipeline_run_log`; `control.watermark`. 
- **A failure here is a pipeline finding, not automatically a generator bug.** Verify separates `generator problems` from `pipeline findings`; e.g. "update to incremental row whose cursor did not move is expected to be missed".

## Scenarios
| Scenario | Behavior |
|---|---|
| `daily` | Normal day: new loads (+trip+delivery events+fuel), new/updated/deleted customers, new/updated/deleted maintenance, `GEN_LOAD_STATUS_CHANGE_PCT` load-status updates (cursor NOT moved ⇒ pipeline finding); volumes `GEN_*`. Deletes only unreferenced rows; delete limit. |
| `late_arriving` | Incremental rows dated at/before current watermark ⇒ not re-extracted. |
| `bad_data` | Nulls, bad enums, orphan keys, duplicate keys ⇒ pipeline findings (not "fixed" in generator). |
| `bulk_delete` | Delete many at once; **explicit `--allow-bulk-delete`** to pass `GEN_MAX_DELETE_PCT`; leaf tables only (`maintenance_records`, `safety_incidents`, `delivery_events`) — referenced rows would orphan, that is `bad_data`'s job. |

IDs continue from `MAX(id)`, keep real format (`CUST00001`,`DRV00001`,`TRK00001`,`TRL00001`,`RTE00001`,`FAC00001`,`LOAD00000001`,`TRIP00000001`,`FUEL00000001`,`EVT00000001`,`MAINT00000001`,`INC00000001`). Incremental dates `max(MAX(cursor), watermark)+1 day`. References point to existing rows; orphans only in `bad_data`. Mongo values strings. `random.Random(seed)`, same seed same data.

## Running a cycle
```bash
# local/dev only; do NOT commit .env; set env inline (GEN_ALLOW_WRITE=1 passed inline, not a python arg)
export GEN_ALLOW_WRITE=1 GEN_ALLOWED_HOSTS=localhost,127.0.0.1
uv run python -m generators.gen --scenario daily --seed 42 --scale normal   # needs GEN_ALLOW_WRITE=1 + GEN_ALLOWED_HOSTS
make ingest ENV=dev
make dbt-build ENV=dev                                                       # NOT publish-marts
uv run python -m generators.verify.run                                       # read-only; latest manifest
```
dry-run + verify-only + backup/restore:
```bash
uv run python -m generators.gen --scenario daily --seed 42 --scale small --dry-run   # plan + guards; no writes
uv run python -m generators.verify.run --manifest generators/out/manifests/<run_id>.json
uv run python -m generators.backup.dump
uv run python -m generators.backup.restore generators/out/backups/<stamp>   # guarded write
```
or `make sim-cycle ENV=dev` / `make sim-generate ENV=dev` / `make sim-verify ENV=dev` (`sim-cycle` = generate → `make ingest` → `make dbt-build ENV=dev` → verify; **no `publish-marts`**). 

**Before any first write:** confirm local/dev, printed hosts checked, guards satisfied, backup taken. 

## Troubleshooting
| Message | Cause and fix |
|---|---|
| `GEN_ALLOW_WRITE=1 is required before the generator writes` | Safety flag off. Set `GEN_ALLOW_WRITE=1` for a local/dev run only. |
| `<system> host '<host>' is not in GEN_ALLOWED_HOSTS` | A MySQL/Mongo/Postgres host not allow-listed. Fix host or add it only if dev. |
| `Missing required environment variables: ...` | Names listed; add to `.env` (not committed). |
| `deleting N of M rows exceeds GEN_MAX_DELETE_PCT=...` | Too many deletes. Lower amount, or `bulk_delete` + `--allow-bulk-delete`. |
| `... must be one of ...` / `... must be an integer` | Bad `GEN_*`/scale value. |
| `no manifest found; pass --manifest or run generators.gen first` | verify before a manifest exists. |

## Design rules
- `core/` never touches a database. `sources/` changes one table, knows nothing about scenarios. `scenarios/` chooses mix/amounts, never writes SQL. `verify/` read-only. `connections/pg.py` read-only for verify.
- Imports one way: `gen.py` → `scenarios` → `sources` → `connections`; `verify` → `manifest` + `connections/pg.py`.
- stdlib `random` seed only; **no new dependencies**; parameterized queries; no `float`/`double` for money. 
- Never write production; never `publish-marts`; restore guarded; `GEN_ALLOW_WRITE=0`. 
- repo naming/typing/lint (`AGENTS.md`, `ARCHITECTURE.md`); `make lint-fast`/`make py-test`/`make docs-check`.

## Layout
```
generators/
├── README.md
├── .gitignore                 only generated output (out/, output/, dumps); backup/ package tracked
├── gen.py
├── config/  settings.py guards.py
├── connections/  mysql.py mongo.py pg.py
├── core/  rng.py ids.py dates.py names.py fake_values.py changes.py
├── sources/mysql/  customers drivers trucks trailers routes facilities loads trips fuel_purchases
├── sources/mongo/  delivery_events maintenance_records safety_incidents
├── scenarios/  base.py daily.py late_arriving.py bad_data.py bulk_delete.py
├── manifest/  models.py writer.py
├── verify/  run.py bronze.py silver.py gold.py audit.py control.py report.py
├── backup/  dump.py restore.py
├── out/  backups/ manifests/ reports/   (gitignored)
└── tests/  unit/ integration/
```
No `__init__.py` (namespace packages). No `generators/env.generator.example`. 

## Related
`AGENTS.md`, `ARCHITECTURE.md`, `.env.example`, `contracts/sources/`, `scripts/ingestion.py`, `docs/TESTING.md`, `docs/MAKEFILE.md`.
