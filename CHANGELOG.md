# Changelog

**Purpose:** Record notable changes and breaking-contract decisions for each release.

**Audience:** Maintainers, reviewers, and operators upgrading the warehouse.

[Root README](README.md)

All notable changes to Fleet-dbt-warehouse are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres
to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Versions match `pyproject.toml`; no release tag has been cut, and no `release.yml`
or `cleanup-ci.yml` workflow is tracked yet. All current work is listed under
`Unreleased`.

## [Unreleased]

### Changed

- Upgraded `Fleet.DataPipeline.Api` and tests to .NET 10 (client targets `net8.0;net10.0`), added `global.json`, and updated Docker/CI/Makefile. The read-only API now enforces `X-Api-Key` (`FLEET_API_KEY`, required outside Development), serves Swagger only in Development, applies fixed-window rate limiting, uses configurable DB command timeouts, and exposes `/health/ready` plus `/pipeline/freshness` (stale returns 200 with `isStale: true`). Added month-range filtering (`monthStartDateTo`), `GET /pipeline/runs/{id}`, monthly summary (SUM/COUNT only), and CSV export (max 10,000 rows, formula-injection guarded). Added `sql/scripts/12_fleet_api_ro_role.sql` and dbt `grants.select` for `fleet_api_ro` on the mart. Client bumped to `0.2.0` with API-key support and methods for the new endpoints.

- The Makefile now exports `FLEET_API_KEY` (from `.env` or the shell) so `make api-run` passes it to the .NET API; `api/API.md` documents the variable.
- Final audit remediation verified on the CI-prefixed Docker stack and read-only `fleet_warehouse`: dbt passed all 403 resources in both incremental and full refresh with 0 `state.sql` differences over 40 relations, 0 bronze-to-silver delete drift, 0 raw PII columns in silver, 68 `make stream-test` tests in Docker, 309 Python tests passed, 468 dashboard tests passed, and 52 API tests passed; pending warehouse repair, rollback, untested items and known limits moved to `DEPLOYMENT.md` §15.
- `fleet_report_weekly` logs loads, revenue, completed deliveries, and on-time delivery rate for the previous completed week. Empty weeks produce an explicit no-data summary.
- Incremental extraction includes both endpoints of each contract's lookback. Bronze preserves the ingestion time of identical rows. Each table load reports source and bronze key differences and payload checksums to audit.
- Confirmed MySQL and MongoDB hard deletes are audited by key and removed through the Postgres marts. The batch rejects all deletes if a table exceeds its configured delete limit.
- Ingestion rejects duplicate business keys and values below declared source minima. Checkpoints advance together after the batch passes validation.
- The utilization and truck-cost marts include every trip at its own equipment and dispatch grain. Reconciliation compares their measures with the complete trip input.
- Silver protects driver licenses, birth dates and fuel cards before Gold joins drivers and events.
- Airflow enables stale-batch recovery by default and starts the cleanup DAG unpaused on new installations.
- `make backfill` lands one historical source date range without changing the daily watermark.
- Windows uses the Java-enabled Docker image for `make stream-test` when Java is unavailable locally.
- Reconcile distinct stream and Gold delivery IDs by scheduled UTC date. Keep
  status, cause, and stage evidence separate and report the recorded cutoff.
- `make ask-eval` now honours `ASK_EVAL_ARGS` (for example `ASK_EVAL_ARGS="--max-calls 5"`, default 20): every provider attempt including retries and fallback models spends one call, the run stops at the first 429 instead of retrying or falling back, a spent budget stops the run with `MODEL_CALL_BUDGET`, and a failed check prints the model SQL plus expected versus actual columns; credentials are never logged.
- README Architecture diagram and tech stack now include Terraform; the diagram shows it provisioning the Databricks platform layer (Unity Catalog catalog, `marts` schema, SQL warehouse and optional grants).
- Terraform `bi_group_name` is now optional (default `null`): `databricks_grants.marts_bi` uses `count` and creates no grant when it is unset, `bi_group_name` rejects whitespace-only values, `bi_group_name`/`bi_grant` outputs return `null` when disabled, the `bi_group_grant_has_only_use_schema_and_select` test supplies its own test-only `bi_group_name`, a `bi_group_grant_disabled_when_unset` test asserts zero grants when unset, and `terraform.tfvars.example` shows a commented-out optional `bi_group_name`. The placeholder `lotus_bi_reader` was removed; no group name is invented, and `databricks_grants` is authoritative for the schema once a real group is set. `infrastructure/README.md` updated.
- Merged `dashboard-ci.yml`, `docs.yml` and `leaks.yml` into `ci.yml` (14 jobs under one `name: CI`): `dashboard-test`, `gitleaks`, `docs-build` and `docs-deploy` join the existing gates. The Monday 03:00 UTC cron runs only `gitleaks`; every other job has `if: github.event_name != 'schedule'`. Concurrency cancels superseded runs on pull requests only, so a Pages deploy on `main` is never killed mid-flight. `deploy.yml` still keys off the workflow name `CI` and is unchanged. Site facts, README figures and `DEPLOYMENT.md` §5 now count jobs from `ci.yml` alone.
- Removed the duplicate short companions `docs/ARCHITECTURE.md` and `docs/DEPLOYMENT.md`; the root `ARCHITECTURE.md` and `DEPLOYMENT.md` remain the single source of truth. Inbound links in `docs/TESTING.md`, `docs/DBT.md`, `docs/DESIGN_DECISIONS.md` and `SECURITY.md` now point at the root documents, and root `DEPLOYMENT.md` gained a short `docs.yml` section.
- The root README now puts "Project at a glance" and "Data quality and testing" directly after "Highlights", so a reader sees what the project does and how it is guarded before the architecture walkthrough.
- `airflow/dags/fleet_dbt_daliy.py` was renamed to `fleet_dbt_daily.py`; the DAG id `fleet_daily_load` and its schedule are unchanged, and the DAG-structure tests follow the new filename.
- Documentation is unified on US English (`license`, `behavior`, `color`); test module filenames and the unit-test naming convention keep the spelling they were created with.
- Stale figures were refreshed from the measured commands: 203 root tests, 247 Python/Airflow tests combined, 84.96% `make py-cov` coverage and 402 manifest entries.
- Consolidated the gold layer from 13 models (7 dimensions, 6 facts) to 9 models (6 dimensions, 3 facts): `dim_equipment` replaces `dim_trucks`/`dim_trailers`, `fct_shipments` replaces `fct_loads`/`fct_trips`, and `fct_fleet_events` replaces the fuel, maintenance and safety facts. All marts and reconciliation checks read the consolidated models with unchanged mart contracts; asset keys, docs and test counts now reflect 28 models, 366 schema tests and 367 data tests.
- `fct_shipments` now aggregates multiple trips per load: trip measures are summed, the latest trip supplies dimensions and status, `trip_id` is NULL for multi-trip loads, and non-additive rates are derived from totals. The contract, a new unit test, and the docs now describe this grain; the manifest has 402 manifest entries (398 nodes + 4 unit tests).
- All 28 dbt models now enforce contracts, mart columns declare `data_type`, incremental models use `on_schema_change: fail`, and all relationships tests are error severity; 4 unit tests and 3 snapshots were added without rewiring mart grain.
- CI now enforces `COV_MIN=80` in a dedicated `coverage` job with a throwaway Postgres service, checks committed dbt asset keys after `dbt-parse`, and builds dbt unit tests instead of excluding them.
- Airflow dbt run tasks publish manifest-keyed assets; `fleet_batch_cleanup` fails stale batches only when `FLEET_STALE_CLEANUP_ENABLED=true` (default `false`, max age 6 hours). The weekly report DAG remains a skeleton.
- Moved the Streamlit audit payload helper to `site/scripts/streamlit_state.py`; `app.py`, pytest, ruff, site fact collection and site checks now load it from there.
- Moved site-only scripts under `site/scripts/`: `render_site.py`, `site_facts.py`, `check_site_numbers.py`, `site_numbers_allowlist.yml` and `site_lib/`; Makefile, tests and docs now call the new paths.
- `requirements.txt` now installs Plotly for the read-only dashboard alongside Streamlit; the root project site is unchanged.
- Root README and `dashboard/README.md` now describe the implemented dashboard, its Make targets and the read-only role rather than the scaffold.
- Deployment docs now use the repo's actual GHCR path, dbt profile defaults, Compose metadata credentials, tracked workflows and `make verify` contents instead of stale placeholders.
- Staging deploys require the `STAGING_ENABLED` repository variable to be `true`. The staging smoke check follows a successful deployment.

### Fixed

- Spark applies the event-time range and watermark in the PostgreSQL query that feeds service windows and detention alerts.
- The truck-cost API and .NET client preserve null truck and calendar attributes in monthly mart rows.
- Dashboard test execution and documentation counts use the requirements overlay's Python so Streamlit imports resolve on Windows.
- Local Spark tests use pytest's Python interpreter for worker processes.
- Fixture reruns can reapply the audit bootstrap and build incrementally with the declared numeric precision.

- An over-long question now fails with the specific `QUESTION_TOO_LONG` reason and its own safe message, raised before any model call, instead of the generic `MODEL_BUSY`.
- Ask now computes timestamps in UTC: the demo DuckDB connection sets `TimeZone = 'UTC'` and the live read-only transaction sets `SET LOCAL TIME ZONE 'UTC'`, so `date_trunc('day', ...)` returns the UTC day instead of the server-local day; the QA day-boundary test runs under `TZ=UTC` and `TZ=Asia/Kolkata`.
- The source generator now floors every new incremental cursor at the control watermark (`max(MAX(cursor), watermark)+1 day`), so a source that was restored behind an advanced watermark no longer strands rows that the strict `>` extraction bound skips; `execute()` applies inserts in foreign-key order so a partial failure cannot orphan a source row, and `bulk_delete` refuses tables that other rows reference.
- The coverage gate moved out of `unit-tests` into a `coverage` job that runs `make py-cov COV_MIN=80` against a throwaway Postgres service with full git history, so the smoke reachability check and the site freshness check no longer fail it.
- Regenerated `site/facts.json` after `scripts/publish_marts.py` changed and refreshed the CI job count to 10 in `index.html`, `README.md` and the docs.
- Fixed the dashboard header crash from a non-numeric column spec and completed the shared KPI markup, styles and smoke coverage for the new data-as-of chips, trends, deltas and stale banner.
- Fixed duplicate `shipment_key` failures in `fct_shipments` when a load has several trips (for example `LOAD00000001` in the fixtures).
- Declared explicit precision and scale for every numeric dbt contract column across silver, gold, marts and snapshots, so runs no longer warn about unspecified numeric precision or report false schema drift against `on_schema_change: fail` models. The ingestion Databricks probe now closes its connection instead of leaving it for interpreter shutdown.
- Added a deterministic digest of the tracked inputs to `site/facts.json`, regenerated the committed facts and refreshed the published test counts, so the site freshness check stops failing after source changes that leave the derived numbers unchanged.
- Excluded `meta.*` collector facts from the rendered and Streamlit-injected site payload, keeping the browser smoke check aligned with the committed fallback JSON.
- Made the KPI change-marker test independent of `DASHBOARD_DEMO`, which is intentionally enabled in the dashboard CI workflow.

### Added

- Read-only .NET 8 API under `api/` (`/health`, `/marts/truck-cost-monthly`, `/pipeline/runs` from `audit.v_batch_summary`) with Npgsql, Swagger, parameterised queries, pagination, `decimal` money, read-only connections and transactions, no PII or write endpoints, and environment-driven connection and `FLEET_MARTS_SCHEMA` (default `ci__marts` for local fixtures). Added the `Fleet.DataPipeline.Client` NuGet library (`0.1.0`) under `client/`, xUnit endpoint/query/client tests plus optional warehouse-backed tests, a non-root multi-stage `api/Dockerfile`, and `.github/workflows/api.yml` to build and test on pull requests and publish `ghcr.io/nitinx12/fleet-data-pipeline-api:0.1.0` plus the `0.1.0` NuGet package to GitHub Packages on `main`. README updated.

- Run the fixture pipeline on a laptop or in GitHub Codespaces with `make demo-local` and a dedicated PostgreSQL 16 service. `make demo-down` stops the service and keeps the demo data.

- **Ask the pipeline:** standalone read-only dashboard page that turns an untrusted question into one model-written `SELECT`, validates it with a fail-closed sqlglot guard against only the allowlisted `audit` / `control` / `realtime` views, runs it read-only with a row cap and statement timeout, and shows a deterministic caption, table, shape-based Plotly chart, SQL, guard badge, safe reason-coded errors and replay/live status. Includes provider-agnostic OpenAI-compatible `[llm]` configuration with `model`, `fallback_models`, `Retry-After`, short-429 retry and long-429 / 404 / 5xx fallback; no result rows are sent to the model. Three recorded suggestion chips work without an LLM; live mode uses `dashboard_ro`, demo replays fixtures in in-memory DuckDB. Per-session question cap, UTC-to-IST rendering, offline tests, at least 15 golden questions, optional `make ask-eval`, `openai` / `sqlglot` / `duckdb`, and documentation. No SQL migrations, new grants, PII, marts/silver/gold/bronze access, or batch gating.

- Terraform layer under `infrastructure/terraform/`: one Unity Catalog catalog, one `marts` schema, one SQL warehouse (`fleet-<environment>-marts-warehouse`, serverless off, auto-stop default 10 minutes) and an optional schema grant of `USE_SCHEMA` + `SELECT` to `bi_group_name`, built by the reusable `modules/databricks` module with the `databricks/databricks` provider pinned to `= 1.146.0` (lock file committed) and authenticated only from `DATABRICKS_HOST`/`DATABRICKS_TOKEN`, never from a `.tfvars` file. `make tf-init`, `tf-fmt`, `tf-validate` (no credentials; runs `terraform test` against a mocked provider), `tf-plan`, `tf-apply`, `tf-destroy` (both behind `confirm_destructive`, also enforced by the Makefile smoke test) and `tf-output` were added; `ci.yml` gained a `terraform-validate` job (15 jobs now) that installs Terraform 1.17.3 from checksum-verified releases with no secrets; `infrastructure/README.md` documents what Terraform does not own (tables, dbt models, `control`/`audit` objects, the BI group itself) and that state is local-only for now.

- `.github/workflows/docs.yml`: builds dbt docs with `dbt parse` then `dbt docs generate --empty-catalog --no-compile` (dummy profile env, no warehouse; `--no-compile` is required because `CompileTask` opens a connection even with `--empty-catalog`) on PRs and pushes to `main`, and deploys the static site to GitHub Pages from `main` only. Actions are SHA-pinned, both jobs have `timeout-minutes`, output goes to `dbt-site/` (not the tracked `site/` tree), and the trigger also watches `uv.lock` / `pyproject.toml`.
- SQL schema test suites mirroring the silver/bronze `lp_check_*` layout for the `gold` schema (`sql/tests/schema/gold/`, 9 tables) and the `marts` schema (`sql/tests/schema/marts/`, 6 marts + `assert_marts_reconcile_to_facts`): table presence, primary keys, bad dates, orphan rows (marts FKs resolve into `gold`), business rules (`is_true` flags, `not_in_future`, arithmetic identities, `idle_share`-style ratio checks; marts ratio identities re-check the stored non-additive rates), numeric ranges, schema contract, duplicate rows, domain values, and not-nulls. An eleventh test per schema, `11_lp_check_extra_uniqueness.sql`, adds hand-written uniqueness beyond dbt `unique`: `fct_fleet_events (event_category, source_record_id)`, `fct_delivery_events.event_id`, `dim_date.date_day`, `dim_routes` lane key, and mart grain keys. All read-only `DO $$` blocks, run with autocommit (psql / pg_cron / runner).
- **Source generator** (`generators/`): a guarded, seeded generator that inserts/updates/deletes rows in the MySQL and MongoDB source databases (local/dev only), then the normal `make ingest` + `make dbt-build ENV=dev` pipeline runs; each run writes a manifest of exactly what changed; a separate read-only `verify` tool reports PASS/FAIL per check plus separated **pipeline findings**. Adds `make sim-cycle`, `make sim-generate`, `make sim-verify` (never `publish-marts`). Renamed misspelled `generators/secenarios/` to `generators/scenarios/`. Requires `GEN_ALLOW_WRITE=1` + `GEN_ALLOWED_HOSTS` + `GEN_MAX_DELETE_PCT`; `GEN_ALLOW_WRITE` ships `0`. No new dependencies.
- Pytest `testpaths` now also collects `generators/tests` (`unit`/`integration` markers; integration needs a throwaway DB).

- `make docs-check` and `make docs-facts`: `scripts/check_doc_facts.py` regenerates the README's `glance` and `quality` regions from `site/facts.json`, then fails on stale counts, placeholder values next to a TODO marker, or a broken relative Markdown link. It is guarded by `tests/unit/test_doc_facts.py`, runs in `make verify`, and runs in the CI `lint` job.
- Negative-path streaming validation tests in `kafka/tests/unit/test_validate.py`: missing payload, malformed and non-object JSON, missing or wrong-typed required fields, unknown fields, the DLQ payload shape and deterministic fault injection; `make stream-test` collects 69 tests.
- Read-only Streamlit/Plotly dashboard under `dashboard/`: allowlisted views in `contracts/views.yml`, fail-closed reader and contract guard, pure status/trust-score logic, a Control > Batch state page, demo fixtures and AppTest smoke coverage; `make dashboard` and `make dashboard-test` were added.
- `sql/scripts/09_dashboard_views.sql`: `dashboard_ro` role, explicit grants on four aggregate views and `control.v_batch_current`; applied by `make db-init` and `make db-init-audit`.
- `make py-cov`, `py-cov-report`, `dbt-asset-keys`, `dbt-asset-keys-check`, `dbt-unit` and `pipeline-stats`; pytest-cov reports 84.21% coverage on `scripts` and `utils`.
- Committed `airflow/assets/dbt_asset_keys.json` and the `fleet_batch_cleanup` DAG for opt-in stale-batch recovery; the `fleet_watchdog` DAG is implemented and observational.
- Provable project-site numbers: generated facts with provenance, a strict
  HTML/JS checker, Streamlit fact injection, a standalone renderer, a
  zero-dependency browser smoke check and `site/SITE.md`.
- Streaming foundation: strict `delivery_events.v1` contract, Kafka topic config,
  `realtime`/`control.stream`/`audit.stream_health` DDL, environment placeholders,
  locked Kafka/Spark dependency groups, Make targets and contract alignment checks.
- Kafka-free streaming unit tests for environment guards, strict schema validation,
  contract alignment and ARRIVED/DEPARTED lifecycle expansion.
- Replay producer with fixture/live readers, strict JSON publishing by idempotency key,
  deterministic duplicate and late faults, and a `scripts/stream_producer.py` launcher.
- Spark speed-layer job and opt-in stack: strict value validation with DLQ routing,
  idempotent `realtime` raw upserts, watermarks, 15-minute service windows, detention
  alerts, append-only health records, guarded admin scripts, `kafka/Dockerfile`,
  `kafka/compose.yml` and Kafka-free/static Spark unit tests.
- Airflow stream observability: watchdog lag/freshness probes, redacted breach
  alerts, an observational `reconcile_stream` task that records drift without
  failing the daily batch, thin launchers and the Airflow image's Kafka client.
- CI gates for the speed layer: a broker-free `stream-tests` job and a pinned
  `sha-<commit>-stream` image build with an in-image import smoke check.
- Airflow orchestration stack: Docker image, compose files, DAGs, helpers,
  callbacks and operational docs under `airflow/`.
- Airflow and alert environment settings, plus batch-context support in the
  ingestion and dbt runner scripts so CLI and DAG runs share one audit trail.
- Gold layer: initially 13 models (7 SCD1 dimensions, `dim_date` and 6 incremental facts),
  `gold_helpers` macros, column descriptions and silver-style tests; consolidated to 9 models above.
- Silver layer: 12 models, `schema.yml` tests and three generic tests.
- Databricks publishing for approved non-PII Postgres marts, with schema
  validation, parallel workers, bounded literal `INSERT` batches, swap recovery
  tables and audit reconciliation.
- Audit loaders for dbt run and test results, `audit.dbt_invocation`, foreign
  keys from every audit table to `control.batch`, and the `v_batch_summary`,
  `v_dbt_results` and `v_data_quality_results` dashboard views.
- Read-only `sql/metadata/01..10` scripts for schemas, tables, columns,
  constraints, indexes, views, sequences, sizes and extensions.
- `sql/scripts/07_pipeline_event_triggers.sql`: task failures and retries write
  deduplicated `audit.error_log` rows, while failed or cancelled batches write
  CONTROL error rows and publish `pg_notify('pipeline_failure', json)` on failure.
- `tests/test_pipeline_triggers.py` covering both failure triggers end to end.
- Reproducible notebook runner and generated executed-notebook handling.
- Detailed `README.md` and `airflow/README.md` covering setup, DAG triggering,
  the daily task graph, audit linkage and troubleshooting.
- `docs/DBT.md` and `docs/TESTING.md` guides covering the dbt project and the
  full current test/check inventory.
- Reproducible `reports/` analytics package: read-only Postgres `gold` SQL
  scripts, shared plotting/db helpers, generated PNGs, findings JSON and
  `reports/INSIGHT.md`; Makefile targets `report` and `report-clean`.
- Folder-based pytest organization under `tests/unit/`, `tests/integration/` and
  `tests/smoke/`, with folder-applied markers and a throwaway Postgres fixture
  that applies `sql/scripts/01..07`.
- Smoke coverage for production imports, required environment settings, Postgres
  reachability and safe Makefile targets, plus `make py-unit`,
  `make py-integration` and `make py-smoke`.
- GitHub Actions CI and deploy workflows with SHA-pinned actions, fixture-backed
  dbt builds, image smoke tests, GHCR `sha-<commit>` images, digest-based
  SSH/Compose staging deploys and manually approved production deploys.
- `leaks.yml` runs checksum-verified Gitleaks over full history with a narrow
  `.gitleaks.toml` allowlist; it replaces the duplicate CI secret-scan job.
- `.github/CODEOWNERS`, pull request and issue templates; `scripts/load_fixtures.py`
  and `scripts/deploy.sh`; a `ci` dbt target with prefixed layer schemas.
- `make db-init-audit` to bootstrap audit/control tables in a CI database without
  applying the production-named `01_init_schema.sql`.
- `make demo` target for a zero-credential fixture build: contracts check,
  audit/control bootstrap, 12 sample payloads and a full dbt build in `ci_demo_*`
  schemas on `fleet_dev`.
- Report scripts aggregate entirely in Postgres SQL and use pandas only for
  plotting and layout, with `make report` regenerating charts and findings JSON.
- Streaming insight section (`reports/scripts/08_streaming.py`): six charts and a
  findings JSON covering micro-batch throughput, contract-reject share, lifecycle
  split, on-time share, detention alert status and monthly event volume from the
  local Kafka replay; wired into `build_all` and `reports/INSIGHT.md`.
- Focused documentation corrections in `contracts/README.md`, `dbt/README.md`,
  `docs/FINDING.md`, `reports/INSIGHT.md`, `ARCHITECTURE.md` and `DEPLOYMENT.md`.

### Changed

- Kafka broker now persists segment data under `KAFKA_LOG_DIRS=/var/lib/kafka/data` so the Compose volume is actually used; the broker service uses `restart: unless-stopped` to match the stream job after host restarts.
- Host stream launchers (`stream_admin`, `stream_producer`, `stream_monitor`, `stream_reconcile`, `stream_job`) load `.env` when `python-dotenv` is installed; containers rely on Compose `env_file` and skip the optional import.
- The Kafka publisher polls after every enqueue and retries on a full local queue instead of raising `BufferError`.
- The stream job normalises Spark's naive timestamps to UTC before watermark and lateness comparisons, so a batch max can be ordered against the checkpoint watermark.
- Dev stream guard now accepts `fleet_warehouse` as an additional local database alongside `fleet_dev` and `fleet_it_*`; CI remains restricted to the prefixed databases.
- Moved the Streamlit audit payload helper into `.streamlit/streamlit_state.py`; the app and tests now load it from the Streamlit config directory.
- Added a Streamlit section to `ARCHITECTURE.md` covering the read-only project site, audit views, payload helper and secrets boundary.
- Expanded the README tech stack with Kafka, Spark, Streamlit, source access, Redis and CI tooling; embedded `assets/screenshots/pipeline_flow.svg`; refreshed test counts and Makefile commands; aligned `docs/SCREENSHOTS.md`.
- Replaced the static landing-page pipeline cards with a detailed Mermaid diagram
  covering the Airflow-orchestrated batch path, source contracts, PostgreSQL
  warehouse layers, Databricks publication, audit/control plane and the planned
  independent streaming path.
- Rewrote the root `README.md` as a concise project front door with an updated
  repository map and links to `docs/DBT.md`, `docs/TESTING.md` and
  `airflow/README.md`.
- `make db-init` now applies `sql/scripts/01..07` in order.
- `make airflow-up` and `make airflow-down` pass `--env-file .env` while keeping
  compose-relative build contexts and mounts intact.
- The Airflow image uses uv `0.5.0`, the Python 3.13 constraints file and a
  full Dockerfile-owned `PYTHONPATH` covering the project venv and Airflow user
  site; `airflow/scripts/*.sh` are marked executable at build time.
- `airflow/compose.yml` accepts `AIRFLOW_IMAGE` so CI and deployments can pin a
  digest while local builds retain the `fleet-airflow:local` default.
- `dbt/models/bronze/sources.yml` no longer hard-codes the warehouse database,
  allowing the `ci` profile to resolve sources in `fleet_dev`.
- The root `.dockerignore` excludes local Airflow state, secrets, caches and
  generated artifacts; `airflow/.gitignore` ignores runtime databases, config
  and Python caches.
- `make clean` removes the generated `out/` directory.
- Makefile dbt targets cover seed, silver, gold, marts, snapshots, build and
  test runs; marts models target the `marts` schema.
- Databricks connections use tuned retry settings and the configured merge
  character budget.
- Deploy digest resolution prints registry errors and falls back to `docker pull`
  when `docker buildx imagetools inspect` cannot resolve a pushed `sha-<commit>`
  image.

### Removed

- Stale references to the placeholder `AIRFLOW.md` and `PROJECT.md` documents
  from the Airflow README.

### Fixed

- Parallel mart first loads now open one Databricks connection per writer before
  consuming, so a fast worker cannot reuse a single connection and starve others.
- Spark stream startup no longer resolves Maven packages at runtime; the image's
  bundled jars are used, so the job no longer fails on a read-only Ivy cache.
- Watchdog lag probes import `TopicPartition` from the public `confluent_kafka`
  namespace, so `make stream-monitor` runs on the locked client version.
- Kafka broker healthcheck timeout raised to 20s so the CLI tool can complete and
  the streaming stack becomes healthy on slower local hosts.
- Streaming wiring now uses one advertised broker listener per network, a local
  `fleet-stream:local` image, the external `9094` port, reachable Postgres hosts in
  Compose, the contract stream name in watchdog probes, and Airflow run ids in
  reconciliation audit rows.
- Producer rejects now reach the prefixed DLQ with a reason and original payload;
  the stream image installs live-source clients, loads Spark defaults, records its
  commit SHA and carries the files its import smoke check needs.
- CI installs stream-test dependencies before running the Kafka-free suite, and
  deploys resolve and export the immutable stream image digest alongside Airflow.
- Helper scripts now read the project's env names (`PG_DBNAME`, `PG_PASSWORD`,
  `MYSQL_DATABASE`), find `.exe` clients on Windows/WSL and probe with native
  clients before falling back to port checks.
- Renamed `helpers/check_heakth.sh` to `helpers/check_health.sh`; dry-run backups
  no longer require dump tools to be installed.
- `helpers/protect_env.sh` uses anchored path patterns, allows `.env.example`,
  and installs a pre-commit hook pointing at its real location.
- `helpers/monitor_logs.sh` runs under `set -euo pipefail` with guarded probes.
- `.githooks/pre-push` uses LF endings so `set -euo pipefail` works in bash.
- `make airflow-test` runs the orchestration suite from `airflow/tests/` with
  `PYTHONPATH=airflow`.
- DAG integrity, daily structure, ingestion tier and watchdog test paths now
  resolve correctly inside the Airflow image.
- The Airflow image copies the correctly named `requirments-airflow.txt` file,
  and `airflow/compose.yml` no longer overrides `PYTHONPATH`.
- `utils.audit` validates audit labels, target layers, counts and tolerances
  before writing; task audit rows close on `BaseException`.
- Earlier Makefile bootstrap and pre-push hook path breakages.
- Ingestion audit logging and verification were hardened.
- Fixture loading now adds missing referenced rows so the full dbt fixture build
  passes its relationship tests, and CI bootstraps audit/control before dbt so
  the best-effort audit loader can record the invocation.
- CI supplies `DATABRICKS_SCHEMA`, and Makefile psql bootstrap targets connect
  with `PG_HOST`, `PG_PORT` and `PG_PASSWORD` instead of the local Unix socket.
- Site fact freshness now compares committed file history instead of checkout
  mtimes, so CI does not report generated facts as stale after checkout.
