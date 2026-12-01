# Data quality and testing

**Purpose:** Hold the full verification-gate inventory referenced by the README.

**Audience:** Contributors checking what CI, dbt and Python tests cover.

[Back to README](../README.md) · [Testing inventory](TESTING.md)

| Gate | Verified state | Command |
|---|---|---|
| dbt tests | 367 data tests (366 schema tests: silver 138, gold 168, marts 51, snapshots 9, plus 1 singular); manifest has 402 entries (398 nodes + 4 unit tests) with 0 warn | `make dbt-build ENV=ci`, `make dbt-unit ENV=dev` |
| dbt contracts | All 28 models enforce contracts; mart columns have explicit `data_type`; incremental models use `on_schema_change: fail`; all relationships are error severity | `make dbt-parse ENV=ci` |
| dbt snapshots | 3 snapshots: `snap_customers`, `snap_drivers`, `snap_trucks`; facts and marts remain current-state SCD1 | `make dbt-snapshots ENV=dev` |
| Python tests | 203 collected, coverage TOTAL 84.96% on `scripts` and `utils` with `COV_MIN=80` | `make py-test`, `make py-cov` |
| Airflow tests | 44 collected (247 Python/Airflow combined) | `PYTHONPATH=airflow uv run --no-sync pytest airflow/tests` |
| Dashboard tests | 71 collected and passing outside the root `testpaths` | `make dashboard-test` |
| Airflow assets | Manifest-keyed keys committed in `airflow/assets/dbt_asset_keys.json`; `fleet_batch_cleanup` is opt-in with a 6-hour max age | `make dbt-asset-keys-check` |
| Contracts | 12 sources aligned by index, YAML and dbt source names | `make contracts-check` |
| CI | 10 jobs in `ci.yml`, 1 job in `dashboard-ci.yml`, plus 1 secret-scan job in `leaks.yml`; coverage gate, asset-key check and dbt unit tests are included | `.github/workflows/ci.yml`, `.github/workflows/dashboard-ci.yml`, `.github/workflows/leaks.yml` |

A failed contract or data test blocks downstream work, and retries are for transient connection errors only. `make pipeline-stats ENV=dev` reports median and p95 run time plus the largest loaded table read-only from `audit.*` and `sql/metadata/09_list_table_sizes.sql`.

Current gaps: the weekly report DAG is still a skeleton; snapshots are not wired into SCD2 fact/mart joins; production data rollback, tested backup/restore and Python version alignment remain open.
