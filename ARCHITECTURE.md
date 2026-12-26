# Architecture — fleet dbt warehouse

**Purpose:** Define the authoritative design, ownership, and failure model of the daily warehouse.

**Audience:** Engineers, reviewers, and operators changing the pipeline or its contracts.

[Root README](README.md)

Blueprint of the daily fleet warehouse: what each component is, why it exists, how data and control flow through it, and what is owned by whom. `DEPLOYMENT.md` describes how this design is built, shipped and run.

---

## 1. Purpose and design principles

The warehouse turns two operational source systems into governed, reusable BI marts. Every rule below is enforced by code, contract or CI check.

| Principle | Implementation |
|---|---|
| dbt owns all transformation | SQL lives in `dbt/models`; Python only extracts, loads, publishes and audits. No transformation in ingestion, stored procedures or the sync job. |
| Raw history is preserved at one boundary | `bronze` is written only by ingestion/fixture loading; dbt reads it through `{{ source('bronze', …) }}` and never writes to it. |
| Contracts guard every boundary | `contracts/sources/*.yml` defines source columns, types, keys, extraction mode, freshness and expected counts. Ingestion enforces them at runtime; `make contracts-check` checks index/name alignment. |
| Every step is safe to run twice | Incremental upserts on business keys, dbt `delete+insert` with unique keys, watermark reprocessing windows, MERGE-based publishing, batch upserts. |
| Dev and CI never touch production schemas | `ci` prefixes layer schemas with `DBT_SCHEMA_PREFIX`; fixture loading refuses databases outside `fleet_dev`/`fleet_it_*`; production needs `ENV=prod CONFIRM=yes`. |
| Failures leave evidence | `control.batch` holds run state; `audit.*` holds append-only task, dbt, DQ, reconciliation and error records; `pg_notify('pipeline_failure', …)` fires on batch failure. |
| Sensitive data stops at a layer | PII is retained only in `bronze`/selected `silver` models, hashed/masked or dropped in `gold`, and excluded from the Databricks publication allowlist. |

---

## 2. Technology stack

| Area | Technology | Version / pin | Role in the design |
|---|---|---|---|
| Source systems | MySQL `fleet_registry`, MongoDB `fleet_operations` | read-only credentials | 9 relational tables and 3 document collections. |
| Source access | SQLAlchemy + PyMySQL, PyMongo | from `uv.lock` | Contract-driven extraction; the ingestion layer is Python, not dlt. |
| Landing / warehouse | PostgreSQL 16 | `postgres:16` in CI and Compose | `bronze`, `silver`, `gold`, `marts`, `audit`, `control` schemas in one database. |
| SQL bootstrap | `psql` + versioned SQL files | `sql/scripts/01..07` | Creates schemas, audit/control tables, functions, triggers, views and failure events. |
| Transformation | dbt Core + dbt-postgres | `>=1.12.7` / `>=1.11.0` | Models, tests, macros, docs and artifacts; the only transformation engine. |
| dbt package | `dbt-labs/dbt_utils` | `>=1.3.0,<2.0.0` | Shared macros; locked in `dbt/package-lock.yml`. |
| Serving copy | Databricks SQL Warehouse + Delta tables | `databricks-sql-connector[pyarrow]>=4.6` | Read-only BI copy of five approved marts. |
| Orchestration | Apache Airflow 3.3.2, Task SDK, CeleryExecutor | `AIRFLOW_VERSION=3.3.2` | Schedules and observes; never transforms data. |
| Queue / metadata | Redis 7.4-alpine, PostgreSQL 16 | Compose services | Celery broker and Airflow metadata DB. |
| Packaging | `uv` + `uv.lock`, Python 3.12/3.13 | `.python-version` 3.12; image builds 3.13 | Reproducible local, CI and container dependencies. |
| Containers | Docker, Docker Compose, GHCR | multi-stage-style single Airflow image | One immutable image per commit, `sha-<commit>` tag, deployed by digest. |
| Delivery | GitHub Actions, `make`, `bash`, OpenSSH | pinned action SHAs | CI gates, image build, staging deploy gated on `STAGING_ENABLED`, manual production deploy. |
| Quality | pytest, ruff, gitleaks, dbt tests | gitleaks 8.30.1 | Unit/integration/smoke tests, lint/format, secret scanning. |
| Presentation | Streamlit, pandas, SQLAlchemy | `streamlit==1.67.0` in `requirements.txt` | Read-only project site and live audit panel; no warehouse writes. |
| Config / docs | YAML, JSON, Mermaid, Markdown | `.env.example` | Single source of config knobs, contracts index and living blueprints. |

---

## 3. System context

```mermaid
flowchart LR
    classDef src fill:#e3f2fd,stroke:#1565c0,stroke-width:2px,color:#0d47a1
    classDef bronze fill:#fff3e0,stroke:#ef6c00,stroke-width:2px,color:#e65100
    classDef silver fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px,color:#4a148c
    classDef gold fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px,color:#1b5e20
    classDef mart fill:#e0f7fa,stroke:#00838f,stroke-width:2px,color:#006064
    classDef dbrx fill:#ede7f6,stroke:#4527a0,stroke-width:2px,color:#311b92
    classDef ctrl fill:#fce4ec,stroke:#c62828,stroke-width:2px,color:#b71c1c
    classDef orch fill:#e1f5fe,stroke:#0277bd,stroke-width:2px,color:#01579b

    AF["Airflow<br/>fleet_daily_load<br/>0 2 * * * IST"]:::orch
    MYSQL[("MySQL<br/>fleet_registry")]:::src
    MONGO[("MongoDB<br/>fleet_operations")]:::src
    ING["scripts/ingestion.py<br/>contract-driven extract<br/>watermark + batch"]:::bronze
    BRONZE[("Postgres bronze<br/>12 landed tables")]:::bronze
    DBT[["dbt<br/>scripts/run_dbt.py"]]:::silver
    SILVER[("silver<br/>12 staging models")]:::silver
    GOLD[("gold<br/>6 dims + 3 facts")]:::gold
    MARTS[("marts<br/>6 marts + reconcile")]:::mart
    PUB["scripts/publish_marts.py<br/>allowlist + MERGE"]:::mart
    DATABRICKS[("Databricks Delta<br/>5 approved marts")]:::dbrx
    BI["BI / dashboards"]:::dbrx
    CTRL[("control.*<br/>pipeline, source_table,<br/>batch, watermark")]:::ctrl
    AUDIT[("audit.*<br/>runs, tasks, dbt,<br/>DQ, reconciliation, errors")]:::ctrl

    AF -->|triggers| ING
    AF -->|triggers| DBT
    AF -->|triggers| PUB
    MYSQL --> ING
    MONGO --> ING
    ING --> BRONZE
    BRONZE --> DBT
    DBT --> SILVER --> GOLD --> MARTS
    MARTS --> PUB --> DATABRICKS --> BI
    ING -. watermarks .-> CTRL
    DBT -. invocation .-> CTRL
    PUB -. batch .-> CTRL
    ING -. results .-> AUDIT
    DBT -. artifacts .-> AUDIT
    PUB -. reconciliation .-> AUDIT
    CTRL -. failure events .-> AUDIT
```

The control/audit plane is cross-cutting: it is written by Python and SQL functions, not by dbt models, and it is never published to Databricks.

---

## 4. Ownership matrix

| Layer / schema | Platform | Written only by | Read by |
|---|---|---|---|
| `bronze` | Postgres | `scripts/ingestion.py`, `scripts/load_fixtures.py` | dbt, control/audit queries |
| `silver` | Postgres | dbt | dbt gold |
| `gold` | Postgres | dbt | dbt marts, controlled analyst access |
| `marts` | Postgres | dbt | publish job, analysts |
| Databricks `marts` copy | Databricks | `scripts/publish_marts.py` only | BI |
| `control` | Postgres | `control.*` functions, ingestion, Airflow, dbt runner | Airflow, Python, operators |
| `audit` | Postgres | `utils/audit.py`, `utils/dbt_audit.py`, SQL triggers | Airflow summaries, operators |
| Airflow metadata | Postgres | Airflow only | Airflow UI |
| Streamlit presentation | Streamlit Cloud / local | none; `app.py` only reads three `audit` views | Operators and project visitors |

Never write to a layer you do not own. `bronze` is read-only to dbt; the Databricks copy is read-only to everything except the publish job.

---

## 5. Data plane

### 5.1 Contract boundary

`contracts/` is the source of truth for the source → bronze boundary:

- `contracts/sources/*.yml` — 12 contracts: 9 MySQL (`customers`, `drivers`, `facilities`, `fuel_purchases`, `loads`, `routes`, `trailers`, `trips`, `trucks`) and 3 MongoDB (`delivery_events`, `maintenance_records`, `safety_incidents`). Each declares `source`, `landing_table`, `primary_key`, `extraction` (mode, cursor, lookback), typed columns with Mongo `staged_type`/`cast`, FKs, accepted values, row-count baseline/tolerance and freshness.
- `contracts/samples/*.sample.json` — representative payloads used by the fixture path.
- `contracts/sources_index.json` — machine-readable index of contract file, source and baseline count.
- `dbt/models/bronze/sources.yml` — the only dbt source declaration; mirrors the 12 landing tables without a hard-coded database.

`make contracts-check` compares the index, contract files, dbt source names and landing table names. Runtime ingestion additionally validates source columns, bronze schema, primary keys, identifiers and extraction mode against each contract.

### 5.2 Ingestion

```mermaid
flowchart TD
    classDef contract fill:#fff8e1,stroke:#f9a825,stroke-width:2px,color:#f57f17
    classDef src fill:#e3f2fd,stroke:#1565c0,stroke-width:2px,color:#0d47a1
    classDef bronze fill:#fff3e0,stroke:#ef6c00,stroke-width:2px,color:#e65100
    classDef ctrl fill:#fce4ec,stroke:#c62828,stroke-width:2px,color:#b71c1c

    C["12 YAML contracts"]:::contract
    REG["upsert control.pipeline<br/>and control.source_table"]:::ctrl
    B["control.start_batch<br/>one RUNNING batch per pipeline"]:::ctrl
    W["control.get_watermark<br/>lower bound"]:::ctrl
    E["extract from MySQL / Mongo<br/>cursor &lt;= max(source cursor)"]:::src
    ENS["ensure bronze table<br/>contract columns + PK<br/>+ _ingested_at"]:::bronze
    WRITE{"load mode"}:::bronze
    FULL["FULL: stage snapshot, remove absent keys, upsert changes"]:::bronze
    INC["INCREMENTAL: upsert on PK<br/>ON CONFLICT DO UPDATE"]:::bronze
    REC["audit.task_run_log<br/>audit.reconciliation_results"]:::ctrl
    ADV["control.advance_watermark<br/>only after successful write"]:::ctrl
    END["control.finish_batch<br/>SUCCEEDED or FAILED"]:::ctrl

    C --> REG --> B --> W --> E --> ENS --> WRITE
    WRITE --> FULL --> REC
    WRITE --> INC --> ADV --> REC
    REC --> END
```

| Aspect | Behavior |
|---|---|
| Extraction | MySQL and Mongo include both endpoints from the saved watermark minus the contract lookback through the captured maximum cursor. Mongo projects the contract columns and applies string bounds. |
| FULL load | Upsert changed rows after validating the extract count. Batch-wide key reconciliation handles deletes after ingestion, using a separate complete source scan. |
| INCREMENTAL load | Upsert by contract primary key. A null-safe comparison of non-key columns guards each update. |
| Hard deletes | MySQL and MongoDB key reconciliation confirms absences outside the cursor window. Empty extracts cannot authorize deletes. If any table would lose more than `INGEST_MAX_DELETE_PCT` of its landed rows, the batch fails and no deletes commit. Otherwise bronze deletes and the corresponding append-only audit keys commit together. |
| Watermark | Source tasks record candidates after validation and the bronze write. The ingest barrier advances eligible checkpoints in one transaction after every selected source succeeds. A lower source maximum leaves the existing checkpoint in place. |
| Bronze idempotency | Replaying identical inputs preserves each row's values and `_ingested_at`. |
| Batch | Airflow supplies dag id/run id; standalone scripts open their own `fleet_daily` batch. Only one `RUNNING` batch per pipeline is allowed. |
| Audit | Each table load scans source and bronze contract columns. `audit.reconciliation_results` records row counts, SHA-256 checksums and counts of missing, extra, changed and duplicate rows. A scan failure writes `RECON_SCAN_INCOMPLETE` to `audit.error_log`. Findings are observational. |
| Fixture path | `scripts/load_fixtures.py` lands `contracts/samples` through the same bronze writer under `FIXTURE_LOAD=1` and a dev/throwaway database guard; it does not run live extraction or watermark advancement. |

### 5.3 dbt transformation

dbt is structured as a strict funnel: one silver model per bronze table, a conformed star schema in gold, then denormalised BI marts.

```mermaid
flowchart LR
    classDef bronze fill:#fff3e0,stroke:#ef6c00,stroke-width:2px,color:#e65100
    classDef silver fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px,color:#4a148c
    classDef gold fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px,color:#1b5e20
    classDef mart fill:#e0f7fa,stroke:#00838f,stroke-width:2px,color:#006064
    classDef pii fill:#fce4ec,stroke:#c62828,stroke-width:2px,color:#b71c1c

    B1["bronze.mysql__*"]:::bronze
    B2["bronze.mongo__*"]:::bronze
    S["silver: 12 models<br/>cast, dedupe, clean<br/>delete+insert"]:::silver
    P["drivers / fuel / safety<br/>raw PII retained here"]:::pii
    D["gold: 5 SCD1 dims<br/>+ dim_date"]:::gold
    F["gold: 3 incremental facts<br/>keys, watermarks, PII rules"]:::gold
    M["marts: 6 BI grains<br/>mart_key, guarded ratios"]:::mart
    R["assert_marts_reconcile_to_facts<br/>table model"]:::mart

    B1 --> S
    B2 --> S
    S --> P
    S --> D
    D --> F
    F --> M
    F --> R
    M --> R
```

| Layer | Models | Materialisation | Responsibility |
|---|---:|---|---|
| `silver` | 12 | `incremental` / `delete+insert`, `unique_key` = source PK, `on_schema_change: fail` | Rename, `try_cast` Mongo strings, normalise flags, dedupe by latest `_ingested_at`/`loaded_at`, clean blank text and invalid dates. No joins or business logic. |
| `gold` | 9 | 6 dimension tables + 3 incremental facts | Conformed business keys via `gold_key()`/`gold_date_key()`, Unknown member `-1`, SCD1 overwrite, PII hash/mask, fact watermarks. No SCD2 joins. |
| `marts` | 7 | 6 incremental marts + 1 reconciliation table | Denormalised grains keyed by `mart_key`, additive measures, `NULLIF`-guarded ratios, `mart_hash` change detection, `mart_loaded_at` for publishing. |

All 28 models enforce contracts, mart columns declare `data_type` explicitly, and every incremental model uses `on_schema_change: fail`. The manifest contains 366 schema tests (138 silver / 168 gold / 51 marts / 9 snapshots), 367 data tests including 1 singular test, 403 manifest entries (398 nodes + 5 unit tests) at 0 warn severity, and 5 dbt unit tests. Three snapshots (`snap_customers`, `snap_drivers`, `snap_trucks`) capture customer, driver and truck history; facts and marts still read the current-state `dim_*` rows and their grain is unchanged.

`dim_date` is generated from `gold_date_start`/`gold_date_end` with an Unknown row. Facts join to the current SCD1 dimension row; there is no validity-date SCD2 join in the current implementation.

Macros and variables:

| File | Group | Purpose |
|---|---|---|
| `macros/cleaning.sql`, `clean_boolean.sql` | `clean_string`, `clean_date`, `clean_timestamp`, `clean_boolean` | Normalise blanks, empty dates and common boolean spellings. |
| `macros/bronze_incremental_filter.sql` | `bronze_incremental_filter()` | Silver reprocesses bronze rows from `max(_ingested_at) - silver_lookback_hours`. |
| `macros/generate_schema.sql` | `generate_schema_name` | CI prefixes custom schemas; other targets use the custom schema verbatim. |
| `macros/gold_helpers.sql` | `gold_key`, `gold_date_key`, `gold_unknown_key`, `gold_hash_pii`, `gold_mask_tail`, `gold_watermark` | Surrogate keys, Unknown member, PII handling, fact reprocessing window. |
| `macros/marts_helpers.sql` | `mart_key`, `mart_hash`, `mart_ratio`, `mart_month_key`, `mart_watermark` | Mart identity, dimension-change detection, safe division, incremental window. |

| Variable | Default | Used by |
|---|---:|---|
| `silver_lookback_hours` | 24 | Bronze incremental filter in all 12 silver models. |
| `gold_lookback_hours` | 3 | `gold_watermark()` in all three facts. |
| `gold_date_start` / `gold_date_end` | `2015-01-01` / `2035-12-31` | `dim_date` range. |

Fact/mart reprocessing is deliberately wider than a single run: a late bronze arrival or a changed silver row is re-keyed and propagated forward through `silver_loaded_at` → `gold_loaded_at` → `source_gold_loaded_at` → `mart_loaded_at`.

After a new bronze deletion, incremental silver, fact and mart models reconcile their full result sets and remove keys that no longer exist. Silver clears references to confirmed deleted parents that are absent from bronze. Existing relationship tests still reject unexplained references. Gold uses the Unknown dimension member when a surviving event can no longer resolve its dimension key.

The utilization and truck-cost marts use individual silver trips to preserve each trip's dispatch date and equipment. They recompute the current groups, keep unchanged groups' publish timestamps, and remove groups that have lost their last row. Shipment revenue remains at the shipment grain.

### 5.4 Mart publication

```mermaid
flowchart TD
    classDef mart fill:#e0f7fa,stroke:#00838f,stroke-width:2px,color:#006064
    classDef dbrx fill:#ede7f6,stroke:#4527a0,stroke-width:2px,color:#311b92
    classDef ctrl fill:#fce4ec,stroke:#c62828,stroke-width:2px,color:#b71c1c

    A["Postgres marts.*<br/>allowlist of 5"]:::mart
    B["snapshot in one MVCC statement<br/>count, pending, max(mart_loaded_at)"]:::mart
    C["validate mart_key / mart_loaded_at<br/>and Databricks schema types"]:::dbrx
    D{"target table exists?"}:::dbrx
    E["first load: create<br/>status=loading, append, mark ready"]:::dbrx
    F["incremental: MERGE on mart_key<br/>where mart_loaded_at &gt;= watermark"]:::dbrx
    G["row-count reconciliation<br/>source == target"]:::ctrl
    H["audit.reconciliation_results<br/>audit.task_run_log"]:::ctrl
    I["on failure: drop partial table<br/>or restore prior Delta version"]:::dbrx

    A --> B --> C --> D
    D -->|no| E --> G
    D -->|yes| F --> G
    F -. mismatch .-> I
    E -. failure .-> I
    G --> H
```

- Published: `mart_sales_daily`, `mart_equipment_utilization_daily`, `mart_delivery_performance_daily`, `mart_customer_service_monthly`, `mart_truck_cost_monthly`.
- Not published: `mart_driver_scorecard_monthly` (carries a driver display name), `assert_marts_reconcile_to_facts` (not a mart).
- The publisher requires a `mart_key` and a non-null `mart_loaded_at` timestamp, maps Postgres types to Databricks types, and blocks on target schema drift.
- Retry safety comes from the inclusive watermark and MERGE key; a failed first load is dropped, and a failed incremental load restores the captured Delta version.

---

### 5.5 Streaming plane (Kafka)

The Kafka speed layer is implemented, opt-in and observational. It answers questions that cannot wait for the 02:00 IST batch, but it is not a second system of record: MySQL and MongoDB stay authoritative, `bronze → silver → gold → marts` remains the only feed for Databricks, and `realtime.*` is disposable.

| Question | Answered by | Latency |
|---|---|---|
| What was last month's on-time rate per facility? | Batch: `gold.fct_delivery_events` → marts → Databricks | Daily |
| What is each facility's on-time rate right now? | Stream: `realtime.facility_service_window` | Seconds to minutes |
| Which trucks have exceeded the detention threshold while still on site? | Stream: `realtime.detention_alert` | Minutes |
| Do the fast numbers agree with the authoritative ones? | `reconcile_stream` compares the speed layer with gold | Daily |

Rules that keep the paths independent:

- Batch never depends on streaming; `fleet_daily_load` has no Kafka or `realtime` sensor, and reconciliation is the only task that reads both.
- `realtime` is never a dbt source, bronze replacement or Databricks target. It can be truncated and rebuilt from Kafka or the source.
- The stream job is the declared transformation exception: it computes windowed aggregates and detention state outside dbt, and no governed layer reads them.
- The dashboard and watchdog only observe stream health; neither writes to the speed layer.

```mermaid
flowchart LR
    SRC[("MongoDB delivery_events<br/>or fixture sample")] --> PROD["fleet_stream.producer<br/>event-time replay"] --> TOPIC[("Kafka topic<br/>delivery_events.v1")]
    TOPIC --> BAD{"contract valid?"}
    BAD -->|no| DLQ[("DLQ<br/>reason + payload")]
    BAD -->|yes| JOB["fleet_stream.job<br/>PySpark Structured Streaming"]
    JOB --> RAW[("realtime.delivery_events_raw")]
    JOB --> WIN[("realtime.facility_service_window")]
    JOB --> ALR[("realtime.detention_alert")]
    JOB -.-> HEALTH[("audit.stream_health")]
    WD["fleet_watchdog"] -.-> HEALTH
    RAW --> REC["reconcile_stream"]
    WIN --> REC
    GOLD[("gold.fct_delivery_events")] --> REC
    REC --> RECA[("audit.reconciliation_results")]
```

#### 5.5.1 Topics and contract

`contracts/streams/delivery_events.v1.yml` is the only accepted value shape; `kafka/config/topics.yml` declares the infrastructure.

| Property | Value |
|---|---|
| Topics | `fleet.delivery_events.v1` and `fleet.delivery_events.v1.dlq`, prefixed by `KAFKA_TOPIC_PREFIX` (`dev.`/`ci.`) |
| Key | `event_id`, so lifecycle events for one delivery stay ordered in a partition |
| Dedupe key | (`event_id`, `event_type`) |
| Event time | `event_time`; windowing never uses processing time |
| Allowed lateness | 10 minutes |
| Format | UTF-8 JSON containing only contract columns; no PII |
| Event types | `ARRIVED` and `DEPARTED` |
| Partitions / replication | 3 / 1 in local Compose |
| Retention | 7 days, longer than an expected checkpoint outage |
| Compatibility | Strict; invalid, missing or unknown fields go to the DLQ. Breaking changes require a new topic version |

Validation is shared by the producer, the job and `make contracts-check`. A rejected event is never coerced or silently dropped: the DLQ records the reason, original payload and topic/partition/offset.

#### 5.5.2 Producer and job

`STREAM_SOURCE=live` reads MongoDB with read-only ingestion credentials; `STREAM_SOURCE=fixture` replays the bundled sample, so `make stream-demo` needs no source credentials. Replay preserves business keys and original event times, runs in event-time order and is idempotent. Seeded late and duplicate faults are off by default and refused when `ENV=prod`.

One PySpark Structured Streaming application runs the micro-batch queries. Checkpoints own progress; the raw, window and alert sinks upsert on their declared keys, so a retried micro-batch does not duplicate values. Defaults are 15-minute event-time windows, a 10-minute watermark, a 30-second trigger and a 1-minute detention threshold, all supplied by `kafka/fleet_stream/settings.py`.

Events older than the watermark are excluded from windows but kept in `realtime.delivery_events_raw` and counted as `late_dropped`. The next governed batch includes them; reconciliation measures the difference rather than hiding it.

#### 5.5.3 Control, audit and reconciliation

| Object | Purpose |
|---|---|
| `control.stream` | Registry row written by `make stream-up`: name, topic, contract, targets, checkpoint path and enabled state. |
| `audit.stream_health` | Append-only micro-batch and watchdog rows: lag, newest-event age, row counts, rejects and late drops. |
| `audit.stream_delivery_checks`, `audit.stream_delivery_results` | Record the batch snapshot and eligibility cutoff, membership on each side, and separate status and cause. |
| `fleet_watchdog` | Reads Kafka backlog and newest-event age, writes health rows and alerts through the redacted notifier. |
| `reconcile_stream` | Runs in `fleet_daily_load` after `marts_test`; skips with a warning when no stream is enabled. |

Reconciliation pairs distinct `ARRIVED` delivery IDs from `realtime.delivery_arrivals` with Gold delivery facts that have an actual arrival, then groups by facility and scheduled UTC date. The result records differing ID sets even when their counts agree. The recorded cutoff allows recent events to settle. Windows serve live monitoring. The summary notification reports delivery statuses, and stream drift never fails the daily DAG.

#### 5.5.4 Failure model

| Failure | Handling |
|---|---|
| Broker unavailable | Producer retries and exits non-zero; source data remains replayable; batch is unaffected. |
| Job crash or restart | Compose restarts it; the checkpoint resumes and idempotent sinks prevent duplicates. |
| Postgres sink unavailable | The checkpoint does not advance, so the micro-batch is retried. |
| Poison message | Routed to the DLQ with reason and origin; the partition keeps moving. |
| Duplicate event | Upsert on the dedupe key makes the replay a no-op in value. |
| Late event past the watermark | Stored raw, counted as late, included by the next batch and measured by reconciliation. |
| Checkpoint loss | `make stream-reset CONFIRM=yes` truncates only `realtime` tables, then replay rebuilds state. |
| Stream and batch disagree | Drift is recorded in audit; the batch result stays authoritative and publishes normally. |

#### 5.5.5 Operations and limits

`kafka/` holds the producer, job, admin, monitor, Compose stack, image, tests and runbook. `scripts/stream_*.py` are thin launchers, so the same commands work locally, in CI and in Airflow. See `kafka/README.md` for `make stream-build`, `stream-up`, `stream-produce`, `stream-status`, `stream-monitor`, `stream-reconcile` and `stream-reset`.

Declared limits: one local broker with replication factor 1 on a PLAINTEXT internal network, micro-batch rather than millisecond latency, JSON validated by YAML instead of a Schema Registry, and one replayed entity. Production streaming is opt-in and requires explicit confirmation; a shared broker deployment would need replication, TLS/SASL and a revised runbook.

---

## 6. Control and audit plane

Control answers *what is running and from where*; audit answers *what happened and can it be trusted*. They are separate concerns and separate schemas.

```mermaid
flowchart TD
    classDef ctrl fill:#fce4ec,stroke:#c62828,stroke-width:2px,color:#b71c1c
    classDef audit fill:#f8bbd0,stroke:#ad1457,stroke-width:2px,color:#880e4f
    classDef event fill:#fff8e1,stroke:#f9a825,stroke-width:2px,color:#f57f17

    P["control.pipeline<br/>dag id, cron, owner"]:::ctrl
    S["control.source_table<br/>bronze target, load type, PK"]:::ctrl
    B["control.batch<br/>dag_id + run_id unique<br/>one RUNNING per pipeline"]:::ctrl
    W["control.watermark<br/>+ watermark_history"]:::ctrl
    F["control.start_batch / finish_batch<br/>get / advance / reset_watermark<br/>fail_stale_batches"]:::ctrl
    L["audit.pipeline_run_log"]:::audit
    T["audit.task_run_log"]:::audit
    D["audit.dbt_invocation<br/>audit.dbt_run_results"]:::audit
    Q["audit.data_quality_results"]:::audit
    R["audit.reconciliation_results"]:::audit
    E["audit.error_log"]:::audit
    V["audit.v_batch_summary<br/>audit.v_dbt_results<br/>audit.v_data_quality_results"]:::audit
    N["pg_notify('pipeline_failure', json)"]:::event

    P --> B
    S --> W
    F --> B
    F --> W
    B --> L
    B --> T
    B --> D
    D --> Q
    T --> R
    T --> E
    D --> E
    E --> V
    L --> V
    B -->|FAILED / CANCELLED| N
```

| Object group | Examples | Why it exists |
|---|---|---|
| Registry | `control.pipeline`, `control.source_table` | Names the daily pipeline, its cron/owner and every landing table with load type, PK and watermark type. |
| Batch state | `control.batch`, `start_batch()`, `finish_batch()`, `fail_stale_batches()` | Correlates Airflow run ids with warehouse work and prevents overlapping runs of the same pipeline. |
| Watermarks | `control.watermark`, `watermark_history`, `get_watermark()`, `advance_watermark()`, `reset_watermark()` | Supports at-least-once extraction with auditable advances and explicit resets. |
| Append-only evidence | `audit.pipeline_run_log`, `task_run_log`, `dbt_run_results`, `data_quality_results`, `reconciliation_results`, `error_log`, `dbt_invocation` | Immutable evidence for runs, tasks, dbt nodes, tests, counts and errors; triggers block UPDATE/DELETE/TRUNCATE. |
| Failure propagation | `audit.log_task_failure()`, `control.notify_batch_failure()` | Deduplicates error rows and emits `pg_notify('pipeline_failure', …)` for failed batches. |
| Views | `audit.v_batch_summary`, `v_dbt_results`, `v_data_quality_results` | Read-only rollups for operators and Airflow summary notifications. |

`utils/audit.py` writes task, DQ, reconciliation and error rows; `utils/dbt_audit.py` maps dbt `manifest.json`/`run_results.json` into `audit.dbt_invocation`, `audit.dbt_run_results` and `audit.data_quality_results`. The dbt audit step is best-effort: if it fails, the dbt exit code still decides success.

---

## 7. Orchestration

```mermaid
flowchart TD
    classDef orch fill:#e1f5fe,stroke:#0277bd,stroke-width:2px,color:#01579b
    classDef ingest fill:#fff3e0,stroke:#ef6c00,stroke-width:2px,color:#e65100
    classDef dbt fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px,color:#4a148c
    classDef pub fill:#e0f7fa,stroke:#00838f,stroke-width:2px,color:#006064
    classDef ctrl fill:#fce4ec,stroke:#c62828,stroke-width:2px,color:#b71c1c

    PF["preflight<br/>env + connectivity + contracts"]:::orch
    SB["start_batch"]:::ctrl
    T1["MySQL tier 1<br/>drivers, trucks, trailers,<br/>customers, routes, facilities"]:::ingest
    T2["MySQL tier 2-4<br/>loads → trips → fuel_purchases"]:::ingest
    T3["Mongo tier 1<br/>delivery_events, maintenance_records,<br/>safety_incidents"]:::ingest
    ID["ingest_done<br/>assert 12 task rows"]:::ctrl
    S1["silver_run → silver_test"]:::dbt
    G1["gold_dims_run → gold_facts_run → gold_test"]:::dbt
    M1["marts_run → marts_test"]:::dbt
    PUB["publish_marts"]:::pub
    NS["notify_summary<br/>finish batch + send summary"]:::orch
    FAIL["on_dag_failure<br/>finish FAILED"]:::ctrl
    NOTE["redacted failure notification"]:::ctrl

    PF --> SB
    SB --> T1
    SB --> T3
    T1 --> T2 --> ID
    T3 --> ID
    ID --> S1 --> G1 --> M1 --> PUB --> NS
    FAIL -. on failure .-> NOTE
```

| Property | Value |
|---|---|
| DAG | `fleet_daily_load`, `0 2 * * *` `Asia/Kolkata` (02:00 IST = 20:30 UTC previous day), `start_date 2025-01-01`, `catchup=False`, `max_active_runs=1`, `dagrun_timeout=6h`. |
| DAGs paused at creation | Yes; unpausing is a deliberate manual operations step. |
| Ingestion tasks | 2 retries, 5→30 min exponential backoff, 45 min execution timeout, pools `mysql_pool`/`mongo_pool`. |
| dbt tasks | No automatic retry, 60 min timeout, strict `run` → `test` stage ordering. |
| Publish task | 1 retry with 10 min delay, 90 min timeout. |
| Failure handling | Task failures log to `audit.error_log` via SQL triggers; DAG failure closes the batch as `FAILED`, emits `pg_notify`, and sends one redacted notification. |
| Other DAGs | `fleet_watchdog` probes stream health every 15 minutes. `fleet_batch_cleanup` calls `control.fail_stale_batches()` every 15 minutes when enabled (default `false`, max age 6 hours). `fleet_report_weekly` logs the prior completed week’s sales and delivery metrics using a read-only dbt macro. |
| dbt assets | `silver_run`, `gold_dims_run`, `gold_facts_run` and `marts_run` publish manifest-keyed asset outlets loaded from committed `airflow/assets/dbt_asset_keys.json`. CI runs `make dbt-asset-keys-check` after `make dbt-parse ENV=ci`. |
| Scheduling model | Cron and task dependencies still drive execution; assets publish lineage and are not event-driven triggers. |

Airflow runs commands as argv arrays without shell interpolation. The daily DAG uses the audited Python runners. The weekly DAG invokes a dbt macro with the selected target and the reporting week’s date boundaries.

---

## 8. Streamlit project site

`app.py` is an observer, not a pipeline step. It serves `index.html` as the project front door and adds a read-only audit panel; it never writes to Postgres, Databricks or any warehouse layer.

```mermaid
flowchart LR
    classDef ui fill:#e1f5fe,stroke:#0277bd,stroke-width:2px,color:#01579b
    classDef helper fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px,color:#4a148c
    classDef audit fill:#fce4ec,stroke:#c62828,stroke-width:2px,color:#b71c1c

    APP["app.py<br/>two tabs, 60s cache,<br/>allowlisted queries"]:::ui
    HTML["index.html<br/>project site<br/>__LIVE_DATA__ placeholder"]:::ui
    STATE["site/scripts/streamlit_state.py<br/>payload builder + error guidance"]:::helper
    SECRETS["st.secrets['postgres']<br/>.streamlit/secrets.toml ignored"]:::ui
    VIEWS[("audit.v_batch_summary<br/>audit.v_dbt_results<br/>audit.v_data_quality_results")]:::audit

    APP --> HTML
    APP --> STATE
    STATE --> HTML
    SECRETS --> APP
    APP -->|SELECT only| VIEWS
```

| Component | Location | Responsibility |
|---|---|---|
| Host | `app.py` | Renders the site and live tabs, validates the fixed `VIEWS` allowlist, caches reads for 60 seconds and redacts audit-read failures. |
| Payload helper | `site/scripts/streamlit_state.py` | Builds the embedded JSON from the three rollup views, fails closed to empty data, escapes `<` and maps non-finite floats to `null`. |
| Static site | `index.html`, `assets/logo/` | Holds the Mermaid pipeline diagram and documentation links; the placeholder is replaced at render time. |
| Credentials | `st.secrets["postgres"]` | Supplies read-only Postgres credentials in Streamlit Cloud or the ignored `.streamlit/secrets.toml` locally. |

- The live panel exposes run, dbt and data-quality evidence only; no bronze, silver, mart, source or PII rows are queried.
- Missing secrets or a failed audit read produces an empty payload plus a safe, actionable message; the page still renders.
- `make streamlit` is the local launcher; Streamlit Cloud runs the same `app.py` without a separate transformation path.
- The site is not an Airflow asset and does not gate the daily batch.

---

## 9. Security and sensitive data

| Value | Where it may exist | Required handling |
|---|---|---|
| `drivers.license_number` | bronze, silver, `dim_drivers` | Hashed with `gold_hash_pii()` into `license_number_hash`; raw value stops at gold. |
| `drivers.date_of_birth` | bronze, silver, `dim_drivers` | Converted to `age_years`/`age_band`; never in a mart. |
| `drivers.first_name`, `last_name` | Postgres bronze/silver only | Dropped in gold except a controlled `full_name` display value; driver scorecard never leaves Postgres. |
| `fuel_purchases.fuel_card_number` | bronze, silver | Masked to last four digits in `fct_fleet_events`; not published. |
| `safety_incidents.description` | Postgres bronze/silver only | Excluded from gold and from every published mart. |

- All credentials, tokens and the PII salt come from environment variables; `.env` is ignored and `.env.example` holds placeholders only.
- Source credentials are read-only; write credentials are scoped to the Postgres warehouse and the Databricks target schema.
- Notifications pass through a redactor that scrubs URL credentials, Bearer tokens and any env var whose name contains `PASSWORD`, `TOKEN`, `SECRET`, `KEY`, `SALT` or `FERNET`.
- Gitleaks scans full history on PRs, pushes to `main`, a weekly schedule and manual dispatch; `.gitleaks.toml` only allowlists placeholders.

---

## 10. Testing and correctness gates

| Gate | Tool / command | What it protects |
|---|---|---|
| Python lint/format | `make lint-fast` (ruff) | PEP 8, import and formatting consistency. |
| Python tests | `make py-test`, `py-unit`, `py-integration`, `py-smoke` | 214 root tests plus 47 Airflow tests (261 combined) cover ingestion, fixtures, publishing, audit, connections and the Makefile. Integration tests use throwaway `fleet_it_*` databases built from `sql/scripts/01..08`. |
| Python coverage | `make py-cov` (`COV_MIN=80`) and `make py-cov-report` | pytest-cov on `scripts` and `utils`; measured TOTAL is 84.96%. |
| Contract alignment | `make contracts-check` | Index ↔ contract file ↔ dbt source ↔ bronze table name alignment. |
| dbt parse | `make dbt-parse ENV=dev` / `ENV=ci` | Project YAML, refs and macro resolution without querying the warehouse. |
| dbt asset keys | `make dbt-asset-keys-check` after parse | Committed Airflow asset keys match the parsed dbt manifest. |
| dbt unit tests | `make dbt-unit ENV=dev` | Four dbt unit tests run without warehouse data. |
| dbt build | `make dbt-build ENV=ci` after fixtures | All 28 models and the parsed test suite (403 manifest entries, 0 warn) in CI schema prefixes. |
| Airflow structure | `make airflow-test` | DAG graph, tiers, retries, pools, callbacks, redaction and command builders. |
| Secret scan | `gitleaks git --redact -v --config .gitleaks.toml .` | Committed credentials and tokens. |
| Database rules | SQL bootstrap triggers/constraints | Append-only audit tables, one RUNNING batch, valid statuses and watermark monotonicity. |

A failed contract or data test blocks the run; retries are for transient connection errors only.

---

## 11. Current implementation state

This document describes the implemented system. The following gaps are known and tracked rather than implied as working:

- Snapshots exist for customers, drivers and trucks, but no fact or mart was rewired to SCD2; `dim_*` remains current-state SCD1 and the BI grain is unchanged.
- `SOURCE_MODE=live|csv|fixture` is a stated design rule but is not implemented as a unified switch; fixture loading is a separate guarded script and there is no CSV path.
- `contracts-check` validates names/index only, not column-level drift; runtime ingestion does check contract columns.
- `generate_schema_name` uses the custom schema verbatim outside CI, so `dev` and `prod` both resolve `silver`/`gold`/`marts`; `DBT_DEV_SCHEMA` only applies to nodes without a custom schema. Use a throwaway `PG_DBNAME` for local experiments.
- The Kafka speed layer is implemented and opt-in; reconciliation is observational and never fails the daily DAG.
- There is no production data rollback: an image rollback redeploys code but does not rewind warehouse, `audit`/`control` or Databricks state.
- There is no scheduled backup/restore process with defined retention and a tested restore.
- CI tests on Python 3.12 while the image and production run Python 3.13.
- The Codespaces dev container prepares the development tools for `make demo-local`. The fixture demo uses a dedicated PostgreSQL 16 container and runs without Airflow.

---

## 12. Why the design is shaped this way

| Decision | Reason |
|---|---|
| One writer per layer | A single owner makes replay and incident triage deterministic; no silent cross-layer fixes. |
| Contracts before bronze | Downstream code never adapts to source drift; drift is rejected at the boundary. |
| Watermark + lookback instead of pure append | Reprocessing a small window handles late arrivals and changed source rows without full reloads. |
| SCD1 dimensions | Current-state BI questions do not need history today; adding SCD2 later is a dimension change, not a fact rewrite. |
| Marts denormalised, facts normalised | Facts stay joinable and auditable; BI gets simple, fast grains with guarded ratios. |
| Append-only audit with SQL triggers | Evidence cannot be edited by the process being audited. |
| Airflow owns when, scripts own what | The same commands run locally, in CI and in orchestration; no logic hidden in DAG code. |
| Five-mart publication allowlist | A single explicit list prevents PII or unreviewed models from reaching Databricks. |
| Observational streaming plane | Fast answers need a separate store, but only the governed batch may correct published data. |
| Immutable image per commit | A deploy is a digest, so rollback is a redeploy of a known artifact rather than a rebuild. |

---

## 13. Related documents

- `DEPLOYMENT.md` — build, promotion, environments and runbooks.
- `README.md` — repository map and quickstart.
- `docs/DBT.md` — dbt sources, macros, vars and commands.
- `docs/TESTING.md` — test inventory and gaps.
- `airflow/README.md` — orchestration setup and operations.
- `contracts/README.md` — source contract format and ownership.
- `AGENTS.md` — repository rules and permissions.
