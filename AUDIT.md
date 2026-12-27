# Pipeline audit

Branch `audit/pipeline`. The original baseline audit ran against Docker project `fleet-demo-55436`, Postgres `127.0.0.1:55436`, database `fleet_dev`, dbt prefix `ci_audit_`, PostgreSQL 16.16, plus read-only checks against `fleet_warehouse`. Command logs are under the ignored `out/` directory. The working tree already contained changes when the audit started. The audit containers were stopped after verification, with data and checkpoints retained.

**Final state.** T1–T7 are fixed and every FAIL and MISSING item below was rechecked and passed on the isolated CI-prefixed Docker stack and on the local `fleet_warehouse`. Pending warehouse repair and rollback steps, untested items and known limits moved to `DEPLOYMENT.md` §15. See [Final verification](#final-verification--remediation) for measured results and task commit hashes.

## Phase 1 — baseline

| Check | Status | Evidence | Fix commit |
|---|---|---|---|
| Local verification | PASS | `make -e verify` rerun after removing the inherited demo-port override and after the working-tree facts update. Ruff passed, pytest reported 293 passed and 3 skipped, docs had 0 errors, and browser smoke passed (`out/audit-verify-corrected.log`). | |
| Contracts | PASS | `make contracts-check` exited 0 and reported alignment for 12 sources and 1 stream. | |
| Documentation and final lint | PASS | Final `make docs-check` exited 0 with 2 regions, 30 files and 0 errors. Final `make lint-fast` passed with 326 files already formatted. | |
| Fixture demo | PASS | `make demo-local DEMO_PG_PORT=55436 DEMO_SCHEMA_PREFIX=ci_audit_` loaded 74 rows and built 398 dbt resources with 0 warnings, errors or skips. | |
| Airflow tests | PASS | `make airflow-test` exited 0 with 38 passed and 7 skipped. | |
| Dashboard tests | PASS | `make dashboard-test` exited 0 with 468 passed. | |
| Windows `make stream-test` | FAIL | The command reported 65 passed and 2 Spark startup errors. The Windows environment has no `java` on `PATH`. | `dd43903` |
| Stream unit suite in Docker | PASS | `python -m pytest kafka/tests/unit -m unit` in the Java-enabled stream image, with locked dependencies and the checkout mounted read-only, reported 68 passed (`out/audit-stream-unit-docker.log`). | `bc4b3b3` |
| API tests | PASS | `make api-test` exited 0 with 51 passed with warehouse integration disabled. | |
| Full dbt build | PASS | `make dbt-build ENV=ci` on `fleet_dev` reported `PASS=403 WARN=0 ERROR=0 SKIP=0`, including 5 dbt unit tests. | |

## Phase 2 — reconciliation

Postgres checks used `-X` and read-only repeatable-read transactions. The warehouse connection returned `fleet_warehouse,on` before any audit queries. SQL is in `tests/audit/`; aggregate CSVs are under `out/audit-demo-*` and `out/audit-warehouse-*`.

For a repeat check, supply credentials from the existing environment and confirm the database first. Run `psql -X -v silver=ci_audit__silver -v gold=ci_audit__gold -v marts=ci_audit__marts -f tests/audit/reconcile.sql` against the demo. For `fleet_warehouse` use schema values `silver`, `gold`, and `marts` and set `PGOPTIONS` to `-c default_transaction_read_only=on`.

| Check | Status | Evidence | Fix commit |
|---|---|---|---|
| Contract samples to demo bronze | PASS | Expanded samples with `load_fixtures._expand_fixtures` and compared with `keys.sql` and `reconcile.sql`. All 12 tables, 74 rows and 16 total/month comparisons matched (`out/audit-demo-source-compare.txt`). | |
| Real MySQL to bronze | PASS | Read-only MySQL transaction matched counts and distinct keys for all 9 tables. `mysql_reconcile.sql` matched 114 total/month groups after casting each source amount to its contract precision before summing. | |
| Real MongoDB to bronze | PASS | Read-only Mongo aggregation and `reconcile.sql` agreed for 173,320 deliveries, 3,046 maintenance records and 170 safety incidents. All 113 total/month groups matched (`out/audit-warehouse-source-compare.txt`). | |
| Demo and warehouse key integrity | PASS | `keys.sql` returned 39 relations per database with zero null or duplicate keys. `integrity.sql` found zero orphans across 16 bronze and 16 silver references per database. Delivery fact input joins preserved 3 demo events and 173,320 warehouse events. | |
| Demo trip facts to utilization and truck-cost marts | FAIL | `reconcile.sql` found 12,222 miles and 1,719.3000 gallons in the shipment fact and 3,024 miles and 432.7000 gallons in each mart. `integrity.sql` found one shipment containing multiple trips. | `21cd126` |
| Warehouse bronze to silver delete drift | FAIL | `delete_drift.sql` found 7 silver-only customers and 14 silver-only maintenance records with zero bronze-only keys. `reconcile.sql` found 28,070.07 more maintenance cost in silver, gold and the truck-cost mart than in bronze. | `1683559` |
| Demo truck-cost mart to API | PASS | Read-only HTTP pagination matched SQL for 11 rows, 11 distinct mart keys and 7 month groups, including date, money, miles and gallon totals. | |
| Warehouse truck-cost mart to API | PASS | The original first page returned HTTP 500 on a null `truck_id`. After the fix, read-only HTTP pagination matched SQL across 20 pages, 3,969 distinct mart keys and 37 monthly groups, including 36 null truck IDs. Isolated `dotnet test` passed all 52 tests, including the new regression. | `0fb9951` |
| Dashboard live reader | PASS | The production dashboard reader returned the same batch key, pipeline and status as `control.v_batch_current` on both databases with read-only enforced. One row per database (`out/audit-dashboard-live.log`). | |
| Warehouse gold to all six mart tables | PASS | Expanded `reconcile.sql` returned zero count or measure differences and no missing periods across 14 subject/mart pairs, with 37 or 38 groups per pair including overall totals. Mart row counts reflect aggregation to the advertised grains (`out/audit-warehouse-reconcile-expanded.csv`). | |

## Phase 3 — feature probes

MySQL source mutations used Docker `127.0.0.1:53316/fleet_registry`. Streaming used Docker `kafka:9092` on the audit-only network and the verified Postgres sink `fleet-demo-55436-postgres-1:5432/fleet_dev`. The Kafka port was internal to Docker. All probes used contract samples or synthetic changes to those samples.

| Check | Status | Evidence | Fix commit |
|---|---|---|---|
| Idempotent rerun | PASS | `make load-fixtures ENV=ci` and `make dbt-build ENV=ci` reran the same 74 source rows. `state.sql` found 0 differences over 40 relations. All three snapshots reported `INSERT 0 0`. The fingerprint includes bronze `_ingested_at` and excludes build timestamps in derived tables. | |
| Incremental equals full refresh | PASS | Changed one load's revenue and inserted one delivery. Incremental `make dbt-build ENV=ci` and `make dbt-full-refresh ENV=ci CONFIRM=yes` each passed 403 resources. `state.sql` found 0 differences over 40 relations. | |
| Date-range backfill | MISSING | `make help` and `rg -in backfill Makefile scripts/ingestion.py dbt/macros dbt/dbt_project.yml airflow/dags` found no date-range entry point. A source row before the 14-day lookback remained outside bronze after a rerun. | `d5c19f4` |
| Watermark insert, update, late arrival and endpoints | PASS | `python out/audit_mysql_mutations.py` ran the normal MySQL ingestion entry point. A correction on the exact lower date, an insert on the previous watermark date, and an in-window late insert landed. The row one day outside the overlap did not land. | |
| Hard delete in incremental extraction | MISSING | `python out/audit_mysql_mutations.py` deleted an already-landed load in Docker MySQL. The next incremental ingestion left the row in bronze. Extraction uses cursor queries and upserts. | `1683559` |
| Hard delete in full-replace extraction | PASS | In the same probe, a customer deleted from the nonempty source snapshot disappeared from bronze after the full-replace ingestion. Silver delete drift remains a separate failure above. | |
| Schema drift | PASS | In the MySQL probe, removing a contracted column failed the batch and preserved the checkpoint. An extra source column was ignored and did not appear in bronze. | |
| Null source key | PASS | In the MySQL probe, a null key failed the batch and left the checkpoint unchanged. | |
| Duplicate source key and invalid numeric value | FAIL | In the MySQL probe, two rows with the same key and negative revenue produced a successful incremental batch. Bronze retained one key with negative revenue. The primary key prevented a physical duplicate, while the source violation was accepted. | `93d6ef5` |
| Midway failure, recovery and audit | PASS | The MySQL probe raised an error after bronze committed and before watermark advancement. Control recorded `FAILED`, held the prior watermark, and advanced it after retry. The replay preserved the committed row's `_ingested_at`. Three induced failures were recorded as `FAILED`. | |
| Airflow retry state and mocked alert | PASS | Called the production callback on a disposable batch with SMTP and webhook transport mocked. Each mock was called once. Restarting the same run reused the batch ID, advanced the attempt from 1 to 2, and reached `SUCCEEDED`. | |
| UTC month boundary | PASS | `timezone.sql`, run with the session in `Asia/Kolkata`, returned `1\|1`. The `2022-02-01 00:05 +02:00` fixture landed as `2022-01-31 22:05 UTC` and received the January 31 Gold date key. | |
| Kafka replay, duplicate inputs and checkpoint restart | PASS | `out/audit_stream_probes.ps1` replayed 3 samples into 6 lifecycle keys. After restart, the prior health row count held until new input arrived. A 12-message duplicate replay plus one new valid event produced 7 lifecycle keys, with no raw duplicate keys. The consumer continued from batch 0 to batch 1. | |
| Kafka bad input | PASS | The same probe sent an invalid stop type. The invalid event produced 0 raw rows, 1 Spark rejection, and 1 Kafka DLQ message. | |
| Kafka late event exclusion | PASS | Before the fix, the late probe produced a service window for `2019-01-01`. The JDBC reader now puts the predicate in the SQL query. After the fix, Spark reported one late drop. `stream_window.sql` returned `in_window\|1\|1` and `late\|1\|0`. Previously materialized windows were outside the fix. | `bc4b3b3` |
| Stream versus batch deliveries | PASS | `stream.sql` matched the common delivery-arrival scope, with 1 stream and 1 Gold event on the same UTC date and zero unmatched keys. Gold also contained 3 pickups, outside the arrival comparison. | |
| Freshness and stuck batch | FAIL | Read-only `controls.sql` showed the latest warehouse batch still `RUNNING` after 90,067.06 seconds, past the documented default 6-hour stale-cleanup age. Last success was 25.61 hours earlier, within the dashboard's 26-hour freshness threshold when sampled. The deployed cleanup setting was not inspected. | `8f83aa5` |
| PII at the Gold and publish boundary | PASS | `controls.sql` found 11 demo and 150 warehouse license hashes with zero raw matches, 3 demo and 198,942 warehouse fuel-card masks with zero incorrect masks, and no free text on 3 demo or 170 warehouse Safety events. The mocked publisher attempted five marts and never called its publish function for the populated driver scorecard. | |
| PII minimization in silver | FAIL | `controls.sql` counted raw license numbers and birth dates on 11 demo and 150 warehouse silver drivers. Silver retained non-null fuel-card values on all 3 demo and 198,942 warehouse fuel rows. Masking occurs in Gold. | `9e8101e` |
| Run times | PASS | dbt logs measured 19.43 seconds for baseline build, 12.40 seconds for the mutation build, and 21.91 seconds for full refresh. Warehouse `controls.sql` found 113 successful batches with a mean of 608.91 seconds. Batch durations cover different command paths, so the dbt build timings are reported separately. | |

## Number mismatches

- Demo trip rollup compresses 9 trip rows into 3 shipment rows while preserving the sums. Multi-trip shipments have null `trip_id`. Before T3, the utilization and truck-cost marts filtered on that nullable field and dropped 9,198 miles and 1,286.6000 gallons in January 2022; the built-in reconciliation mart used the same filter.
- Warehouse maintenance originally grew from 3,046 bronze records and 5,708,694.74 to 3,060 silver/gold records and 5,736,764.81 because silver incremental upserts left rows after full-replace sources dropped keys. Customers showed the same direction of key drift.
- Direct MySQL sums used floating-point source values and differed from bronze in 110 comparison groups. Casting individual values to the declared decimal scales before aggregation resolved all 110 differences, with no count differences.

## Missing features ranked by risk

1. **High — delete propagation.** Incremental hard deletes left stale rows in bronze (fixed in T1), and full-replace deletes left stale rows in silver.
2. **High — complete trip measures at the mart grain.** Shipment facts roll up multiple trips and retain mileage and fuel (fixed for the two equipment marts in T3).
3. **High — source contract enforcement.** Duplicate source keys and negative revenue reached bronze (fixed in T2).
4. **High — early PII minimization.** Silver retained raw identifiers and birth dates (fixed in T4).
5. **Medium — explicit past-date backfill.** There was no supported date-window run (fixed in T6).
6. **Medium — stale batch recovery in the warehouse.** A running batch exceeded the default cleanup age (fixed in T5).

## What was not tested and why

- Live Databricks publication, real alert delivery, and production writes were outside the audit scope. The publish and notification paths used mocks.
- The Airflow callback and same-run retry used disposable Postgres. A live Airflow scheduler retry and its delay policy were not exercised. Some Airflow tests self-skipped in the local environment.
- The Windows `make stream-test` baseline failed to start a local Spark JVM. The complete test suite passed in Docker, and Docker Spark additionally covered the live broker, checkpoint, replay, invalid event and late-event paths.
- The MySQL source mutation suite used real Docker MySQL. The deployed MongoDB source was reconciled read-only, with no live MongoDB mutation or failover test.
- The dashboard reader was tested with the audit connection forced read-only. Deployment of the dashboard role and external application routing were not tested.

## Final verification — remediation

Task commits, in order: `1683559` (T1 hard deletes), `93d6ef5` (T2 input validation), `21cd126` (T3 multi-trip shipments), `9e8101e` (T4 silver PII), `8f83aa5` (T5 stale batch recovery), `d5c19f4` (T6 date-range backfill), `dd43903` (T7 Windows stream tests), and `df26708` (site facts, documented test counts and Windows runner alignment).

Final verification reused the isolated Docker project `fleet-demo-55436` (`127.0.0.1:55436`, `fleet_dev`, PostgreSQL 16.16, dbt prefix `ci_audit_`, MySQL `127.0.0.1:53316`, MongoDB `127.0.0.1:57037`) and also checked the local `fleet_warehouse`. All Postgres audit SQL ran in read-only repeatable-read transactions (`identity=fleet_dev|on`); command logs and CSVs are under `out/w4-*`, `out/w5-*`, and `out/w6-*`.

| Original FAIL / MISSING item | Status | Recheck evidence | Fix commit |
|---|---|---|---|
| Windows `make stream-test` | PASS | `cmd /d /c "make stream-test"` exited 0 with `68 passed, 1 warning` in Docker (`out/w6-stream-test.log`). | `dd43903` |
| Demo trip facts to utilization and truck-cost marts | PASS | `tests/audit/reconcile.sql` on `ci_audit__*`: both `mart_equipment_utilization_daily` and `mart_truck_cost_monthly` agree with bronze, silver and Gold at 9 rows, 12,222 miles and 1,719.3000 gallons (`out/w6-ci-reconcile.csv`). | `21cd126` |
| Warehouse bronze to silver delete drift | PASS | `tests/audit/delete_drift.sql` returned `0` silver-only and `0` bronze-only for customers and maintenance records on `ci_audit__*` (`out/w6-ci-delete_drift.csv`) and on `fleet_warehouse` (`out/w6-warehouse-audit.log`). | `1683559` |
| Duplicate source key and invalid numeric value | PASS | `python out/final_validation_probe.py` exited 0: duplicate MySQL keys and negative MySQL and MongoDB amounts failed with watermark values and history unchanged; a corrected retry advanced both checkpoints (`out/w6-probe-t2.log`). | `93d6ef5` |
| Freshness and stuck batch | PASS | `tests/audit/controls.sql` showed zero `RUNNING` batches and last success `0.00` hours ago on CI (`out/w6-ci-controls.csv`) and `0.01` hours ago on `fleet_warehouse`. `control.fail_stale_batches()` returned `0` on CI; on `fleet_warehouse` its default 6-hour age failed the stale batch `337` with audit evidence, clearing the blocking lock for the dbt audit load. | `8f83aa5` |
| PII minimization in silver | PASS | `tests/audit/controls.sql`: `0` raw license, birth-date or fuel-card columns on `11` demo and `150` warehouse silver drivers and `3` demo and `198,942` warehouse fuel rows; `11`/`150` correct silver and Gold hashes, age bands and masks, `0` raw matches, `0` safety descriptions (`out/w6-ci-controls.csv`, `out/w6-warehouse-audit.log`). | `9e8101e` |
| Date-range backfill | PASS | `python out/w6_backfill_probe.py` exited 0: `make -e backfill ENV=ci` for `2020-09-01`..`2020-09-02` landed both inclusive MySQL and UTC-boundary MongoDB records, replay was idempotent, normal watermarks and history were unchanged, Gold matched 2 rows per table, and the following dbt build passed all 403 resources (`out/w6-probe-t6.log`). | `d5c19f4` |
| Hard delete in incremental extraction | PASS | `python out/t1_source_probe.py` exited 0: incremental MySQL and full-replace MongoDB deletes removed landed keys and wrote `audit.source_key_deletions`; under-limit, replay, maximum-cursor delete, over-limit guard, partial and empty reads all behaved as specified (`out/w6-probe-t1.log`). | `1683559` |

Final command results:

| Command | Result | Evidence |
|---|---|---|
| `make verify` | PASS — lint-fast 327 files, 309 passed / 2 skipped, docs-check 2 regions / 31 files / 0 errors, site check 0 errors, browser smoke passed | `out/w4-verify.log` |
| `make contracts-check`, `make env-check` | PASS — 12 sources and 1 stream aligned | `out/w2-contracts-check.log`, `out/w2-env-check.log` |
| `make site-check` | PASS — 85 bound numbers, 401 allowed, 0 errors | `out/w1-site-check2.log` |
| `make load-fixtures ENV=ci`, `make dbt-full-refresh ENV=ci CONFIRM=yes` | PASS — 74 fixture rows, `PASS=403 WARN=0 ERROR=0 SKIP=0` in 19.31s | `out/w6-ci-load-fixtures.log`, `out/w6-ci-full-refresh.log` |
| `make dbt-full-refresh ENV=dev CONFIRM=yes` (local `fleet_warehouse`) | PASS — `PASS=403 WARN=0 ERROR=0 SKIP=0`; best-effort audit load landed 31 run rows and 367 data-quality rows in batch 361 | `out/w5-dbt-full-refresh-dev.log` |
| Incremental vs full refresh with fixture mutation | PASS — incremental and full refresh each `PASS=403`; `state.sql` found `0` differences over 40 relations; `timezone.sql` returned `1\|1` | `out/w6-ci-incremental.log`, `out/w6-ci-full-refresh.log`, `out/w6-state-incremental.csv`, `out/w6-state-full-refresh.csv`, `out/w6-ci-timezone-after.csv` |
| `tests/audit/keys.sql`, `integrity.sql`, `delete_drift.sql`, `reconcile.sql`, `controls.sql`, `state.sql`, `timezone.sql` | PASS on `ci_audit__*` and `fleet_warehouse` — 39 key relations, 36 integrity checks, zero orphans or duplicate/null keys, zero delete drift, UTC boundary `1\|1` | `out/w6-ci-*.csv`, `out/w6-warehouse-audit.log` |
| `make airflow-test` | PASS — 38 passed, 7 skipped | `out/w4-airflow-test.log` |
| `make dashboard-test` | PASS — 468 passed | `out/w4-dashboard-test.log` |
| `make api-test` | PASS — 52 passed | `out/w4-api-test.log` |
| `make stream-test` | PASS — 68 passed in Docker | `out/w6-stream-test.log` |

Pending warehouse repair and rollback steps, untested items and known limits are documented in `DEPLOYMENT.md` §15. No production or Databricks writes were made.
