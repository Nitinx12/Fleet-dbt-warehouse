<p align="center"><img src="assets/logo/logo_1.png" alt="Fleet dbt Warehouse logo" width="120"></p>

<h1 align="center">Fleet dbt Warehouse</h1>

A daily analytics warehouse for fleet logistics operations. Contract-validated extracts from MySQL `fleet_registry` and MongoDB `fleet_operations` land in PostgreSQL `bronze`, dbt transforms them through `silver` and `gold` into BI marts, and five approved non-PII marts are published to Databricks. Airflow orchestrates the daily run, a read-only Streamlit site shows live audit status, and a separate read-only dashboard shows batch health from allowlisted control views.

<p align="center">
  <a href="https://github.com/Nitinx12/Fleet-dbt-warehouse/actions/workflows/ci.yml"><img src="https://github.com/Nitinx12/Fleet-dbt-warehouse/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://github.com/Nitinx12/Fleet-dbt-warehouse/commits/main"><img src="https://img.shields.io/github/last-commit/Nitinx12/Fleet-dbt-warehouse.svg" alt="Last commit"></a>
  <a href="https://github.com/Nitinx12/Fleet-dbt-warehouse/issues"><img src="https://img.shields.io/github/issues/Nitinx12/Fleet-dbt-warehouse.svg" alt="Open issues"></a>
  <a href="https://github.com/Nitinx12/Fleet-dbt-warehouse/pulls"><img src="https://img.shields.io/github/issues-pr/Nitinx12/Fleet-dbt-warehouse.svg" alt="Open pull requests"></a>
  <a href="https://github.com/Nitinx12/Fleet-dbt-warehouse"><img src="https://img.shields.io/github/repo-size/Nitinx12/Fleet-dbt-warehouse.svg" alt="Repo size"></a>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/changelog-Keep%20a%20Changelog-8A2BE2" alt="Changelog"></a>
  <a href="docs/"><img src="https://img.shields.io/badge/docs-DBT%20%26%20architecture-FF694B?logo=dbt&logoColor=white" alt="Documentation"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-3776AB?logo=python&logoColor=white" alt="Python 3.12 | 3.13">
  <img src="https://img.shields.io/badge/dbt-Core-FF694B?logo=dbt&logoColor=white" alt="dbt Core">
  <img src="https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL 16">
  <img src="https://img.shields.io/badge/Airflow-3.3.2-017CEE?logo=apacheairflow&logoColor=white" alt="Airflow 3.3.2">
  <img src="https://img.shields.io/badge/Databricks-Delta-FF3621?logo=databricks&logoColor=white" alt="Databricks Delta">
  <img src="https://img.shields.io/badge/Streamlit-FF4B4B?logo=streamlit&logoColor=white" alt="Streamlit">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white" alt="Docker Compose">
  <img src="https://img.shields.io/badge/.NET-8-512BD4?logo=dotnet&logoColor=white" alt=".NET 8">
</p>

<p align="center">
  <a href="https://docs.astral.sh/ruff/"><img src="https://img.shields.io/badge/lint-ruff-D7FF64?logo=ruff&logoColor=black" alt="Ruff"></a>
  <a href="https://docs.astral.sh/uv/"><img src="https://img.shields.io/badge/packaging-uv-DE5FE9?logo=uv&logoColor=white" alt="uv"></a>
  <img src="https://img.shields.io/badge/secret%20scan-gitleaks-C8302F?logo=git&logoColor=white" alt="Gitleaks">
  <img src="https://img.shields.io/badge/tests-pytest%20%2B%20dbt-0A9EDC?logo=pytest&logoColor=white" alt="pytest and dbt tests">
  <a href="docs/DATA_QUALITY.md"><img src="https://img.shields.io/badge/coverage-%E2%89%A5%2080%25-brightgreen?logo=python&logoColor=white" alt="Python coverage gate at or above 80 percent"></a>
  <img src="https://img.shields.io/badge/schedule-0%202%20*%20*%20*%20IST-6f42c1?logo=apacheairflow&logoColor=white" alt="Daily schedule at 02:00 IST">
</p>

**Live demo:** [fleet-dbt-warehouse.streamlit.app](https://fleet-dbt-warehouse-vvdnyjnjo3z4k8gkrjqrhf.streamlit.app/) is a read-only view of the latest pipeline runs, dbt results and data-quality checks. <a href="https://fleet-dbt-warehouse-vvdnyjnjo3z4k8gkrjqrhf.streamlit.app/"><img src="https://img.shields.io/badge/demo-Streamlit-FF4B4B?logo=streamlit&logoColor=white" alt="Live Streamlit demo"></a>

## Tech stack

| Layer | Tools |
|---|---|
| **Sources** | ![MySQL](https://img.shields.io/badge/MySQL-4479A1?logo=mysql&logoColor=white) ![MongoDB](https://img.shields.io/badge/MongoDB-47A248?logo=mongodb&logoColor=white) |
| **Ingestion** | ![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-D71F00?logo=sqlalchemy&logoColor=white) ![PyMySQL](https://img.shields.io/badge/PyMySQL-4479A1?logo=mysql&logoColor=white) ![PyMongo](https://img.shields.io/badge/PyMongo-47A248?logo=mongodb&logoColor=white) |
| **Warehouse** | ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white) |
| **Transformation** | ![dbt Core](https://img.shields.io/badge/dbt%20Core-FF694B?logo=dbt&logoColor=white) ![dbt-postgres](https://img.shields.io/badge/dbt--postgres-FF694B?logo=dbt&logoColor=white) ![dbt_utils](https://img.shields.io/badge/dbt__utils-FF694B?logo=dbt&logoColor=white) |
| **Serving copy** | ![Databricks](https://img.shields.io/badge/Databricks-FF3621?logo=databricks&logoColor=white) ![Delta Lake](https://img.shields.io/badge/Delta%20Lake-00ADD4?logo=deltalake&logoColor=white) |
| **Orchestration** | ![Airflow](https://img.shields.io/badge/Airflow-3.3.2-017CEE?logo=apacheairflow&logoColor=white) ![Celery](https://img.shields.io/badge/Celery-37814A?logo=celery&logoColor=white) ![Redis](https://img.shields.io/badge/Redis-7.4-DC382D?logo=redis&logoColor=white) |
| **Presentation** | ![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?logo=streamlit&logoColor=white) ![Plotly](https://img.shields.io/badge/Plotly-3F4F75?logo=plotly&logoColor=white) ![pandas](https://img.shields.io/badge/pandas-150458?logo=pandas&logoColor=white) |
| **Read-only API** | ![.NET 8](https://img.shields.io/badge/.NET-8-512BD4?logo=dotnet&logoColor=white) ![Npgsql](https://img.shields.io/badge/Npgsql-4169E1?logo=postgresql&logoColor=white) ![Swagger](https://img.shields.io/badge/Swagger-85EA2D?logo=swagger&logoColor=black) |
| **Infra & dev tooling** | ![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white) ![Docker Compose](https://img.shields.io/badge/Compose-2496ED?logo=docker&logoColor=white) ![Terraform](https://img.shields.io/badge/Terraform-844FBA?logo=terraform&logoColor=white) ![uv](https://img.shields.io/badge/uv-DE5FE9?logo=uv&logoColor=white) ![Ruff](https://img.shields.io/badge/Ruff-D7FF64?logo=ruff&logoColor=black) ![Make](https://img.shields.io/badge/Makefile-6D00CC?logo=gnu&logoColor=white) ![Shell](https://img.shields.io/badge/Shell-4EAA25?logo=gnubash&logoColor=white) |
| **CI, delivery & quality** | ![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-2088FF?logo=githubactions&logoColor=white) ![GHCR](https://img.shields.io/badge/GHCR-181717?logo=github&logoColor=white) ![pytest](https://img.shields.io/badge/pytest-0A9EDC?logo=pytest&logoColor=white) ![Gitleaks](https://img.shields.io/badge/Gitleaks-8.30.1-C8302F?logo=git&logoColor=white) |

---

## Highlights

- 12 source tables (9 MySQL, 3 MongoDB) feed 28 dbt models: 12 silver, 9 gold and 7 marts.
- 5 approved marts publish to Databricks; `mart_driver_scorecard_monthly` is excluded because it carries a driver display name.
- 366 schema tests (the generic tests declared in YAML) plus 1 singular SQL test make 367 data tests (every dbt test in the manifest), all at 0 warn, packed into 403 manifest entries (398 manifest nodes plus 5 dbt unit tests, which run model SQL against tiny fixed inputs); 263 collected Python/Airflow tests; 12 source contracts are checked by `make contracts-check`.
- `fleet_daily_load` runs at `0 2 * * *` in `Asia/Kolkata`, with batches and watermarks in `control.*` and `audit.*`.
- PII is reduced early: license numbers hashed, dates of birth banded, fuel cards masked, one driver mart excluded.
- The opt-in Kafka/Spark speed layer writes only `realtime.*` and `audit.stream_health`.
- A read-only Streamlit/Plotly dashboard renders `control.v_batch_current` with freshness SLAs and trust scores; `DASHBOARD_DEMO=1 make dashboard` boots it from fixtures.
- **Ask the pipeline** answers pipeline-health questions with guarded read-only `SELECT`s over only allowlisted audit/control/realtime views; shown SQL, safe errors, recorded suggestions, replay and live modes are supported.
- A read-only .NET 8 API serves `/health`, `/marts/truck-cost-monthly` and `/pipeline/runs` with parameterised queries, pagination and `decimal` money; a small NuGet client package wraps it.

## Project at a glance

<!-- facts:start:glance -->
| Metric | Value | Source |
|---|---|---|
| Source tables / collections | 12 (9 MySQL, 3 MongoDB) | `contracts/sources/*.yml` |
| dbt models | 28 (12 silver, 9 gold, 7 marts) | `dbt/target/manifest.json` |
| dbt tests | 367 data tests (366 schema + 1 singular), 403 manifest entries (398 nodes + 5 unit tests), 0 warn | `dbt/target/manifest.json` |
| dbt snapshots / unit tests | 3 snapshots, 5 unit tests | `dbt/target/manifest.json` |
| Published marts | 5 of 6 `mart_*` models | `scripts/publish_marts.py` |
| Python/Airflow tests | 263 collected (216 + 47) | pytest collection |
| Dashboard tests | 468 | `make dashboard-test` |
| CI jobs | 17 | `.github/workflows/` |
<!-- facts:end -->

## Data quality and testing

<!-- facts:start:quality -->
Schema tests are the generic tests declared in YAML; data tests are every dbt test in the manifest, that is the schema tests plus the 1 singular SQL test. 367 dbt tests split 138 silver, 168 gold and 51 marts, plus 9 snapshot tests and 1 singular test, inside 403 manifest entries (398 nodes + 5 unit tests) at 0 warn severity; all contracts are enforced and all relationships are error severity. Python has 216 collected tests and Airflow 47; coverage is gated at `COV_MIN=80`. 12 source contracts are checked and CI has 17 jobs. Full gate table: [data quality](docs/DATA_QUALITY.md); inventory: [testing](docs/TESTING.md); site numbers: [site facts](site/SITE.md).
<!-- facts:end -->

## Architecture
```mermaid
flowchart TD
  classDef src fill:#e3f2fd,stroke:#1565c0,stroke-width:2px,color:#0d47a1
  classDef bronze fill:#fff3e0,stroke:#ef6c00,stroke-width:2px,color:#e65100
  classDef silver fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px,color:#4a148c
  classDef gold fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px,color:#1b5e20
  classDef mart fill:#e0f7fa,stroke:#00838f,stroke-width:2px,color:#006064
  classDef bi fill:#fff8e1,stroke:#f9a825,stroke-width:2px,color:#f57f17
  classDef ctrl fill:#fce4ec,stroke:#c62828,stroke-width:2px,color:#b71c1c
  classDef orch fill:#e1f5fe,stroke:#0277bd,stroke-width:2px,color:#01579b
  classDef infra fill:#eceff1,stroke:#546e7a,stroke-width:2px,color:#263238
  classDef speed fill:#ede7f6,stroke:#4527a0,stroke-width:2px,color:#311b92
  classDef blocked fill:#fce4ec,stroke:#c62828,stroke-width:2px,stroke-dasharray:5 4,color:#b71c1c
  classDef api fill:#e8eaf6,stroke:#283593,stroke-width:2px,color:#1a237e
 
  AF["Airflow<br/>fleet_daily_load"]:::orch
  TF["Terraform<br/>Databricks platform<br/>catalog + schema + warehouse + optional grants"]:::infra
 
  subgraph sources["Sources"]
    MYSQL[("MySQL<br/>fleet_registry")]:::src
    MONGO[("MongoDB<br/>fleet_operations")]:::src
  end
 
  ING["scripts/ingestion.py<br/>contract + watermark"]:::bronze
 
  subgraph warehouse["PostgreSQL warehouse"]
    BRONZE[("bronze<br/>12 landed tables")]:::bronze
    subgraph dbt["dbt build + test"]
      SILVER[("silver<br/>12 models")]:::silver
      GOLD[("gold<br/>6 dims + 3 facts")]:::gold
      MARTS[("marts<br/>6 BI marts + reconcile")]:::mart
    end
  end
 
  PUB["publish_marts.py<br/>five-mart allowlist"]:::mart
 
  subgraph databricks["Databricks"]
    DATABRICKS[("approved marts<br/>Delta copy for BI")]:::bi
    BLOCKED["excluded: PII<br/>mart_driver_scorecard_monthly"]:::blocked
  end
 
  subgraph control_audit["Control and audit"]
    CTRL[("control.* + audit.*<br/>batches + evidence")]:::ctrl
  end
 
  STREAMLIT["Streamlit site + dashboard<br/>read-only views"]:::orch
 
  subgraph api_layer["API layer"]
    API["Fleet.DataPipeline.Api (.NET 8)<br/>read-only REST + Swagger"]:::api
    CLIENT["API consumers<br/>Fleet.DataPipeline.Client (NuGet)<br/>or any HTTP client"]:::api
  end
 
  subgraph speed["Speed layer (opt-in)"]
    SPEED["Kafka + Spark<br/>fixture replay"]:::speed
    REALTIME[("realtime.*")]:::speed
    STREAMHEALTH[("audit.stream_health")]:::ctrl
  end
 
  MYSQL --> ING
  MONGO --> ING
  ING --> BRONZE
  BRONZE --> SILVER --> GOLD --> MARTS
  MARTS --> PUB --> DATABRICKS
  MARTS -. "not published" .-> BLOCKED
 
  TF -. provisions .-> databricks
  AF -. triggers .-> ING
  AF -. triggers .-> dbt
  AF -. triggers .-> PUB
 
  ING -. watermarks .-> CTRL
  dbt -. invocations .-> CTRL
  PUB -. reconciliation .-> CTRL
  CTRL -. read only .-> STREAMLIT
 
  MARTS -. "truck cost monthly" .-> API
  CTRL -. "batch summaries" .-> API
  CLIENT -. HTTP .-> API
 
  SPEED --> REALTIME
  SPEED -. health .-> STREAMHEALTH
 
  style speed stroke-dasharray:6 4
```
 
The batch path above is the governed warehouse. Alongside it, the opt-in Kafka/Spark speed layer writes only `realtime.*` plus append-only health rows, and the Streamlit site reads only three `audit` views. A separate [dashboard](dashboard/README.md) reads allowlisted `control` views through a read-only role. The [API](api/) serves read-only HTTP endpoints over the truck cost mart and batch summaries. None of them gates the daily batch. See the [Kafka runbook](kafka/README.md) and [architecture section 8](ARCHITECTURE.md#8-streamlit-project-site).
 
## API
 
`Fleet.DataPipeline.Api` is a .NET 8 service that reads from the PostgreSQL warehouse, not from Databricks.
 
| Endpoint | Returns | Source |
|---|---|---|
| `GET /health` | `200` when healthy, `503` when not | Warehouse check |
| `GET /marts/truck-cost-monthly` | Monthly cost per truck, paged | `marts.mart_truck_cost_monthly` |
| `GET /pipeline/runs` | Pipeline batch summaries, paged | `audit.v_batch_summary` |
 
The truck cost endpoint accepts `MonthKey`, `TruckKey`, `TruckId`, `MonthStartDateFrom`, `Sort`, `Page` (default 1) and `PageSize` (default 50).
 
### Run locally
 
```powershell
make api-build
make api-run
```
 
Then open <http://localhost:8080/swagger>. `make api-run` reads the database settings (`PG_*` or `FLEET_DB_CONNECTION`, and `FLEET_MARTS_SCHEMA`) from `.env`. If you start the API another way, set them yourself.
 
### Test and package
 
| Command | Purpose |
|---|---|
| `make api-test` | Run the .NET tests |
| `make api-test-integration` | Also run the warehouse-backed checks |
| `make api-pack` | Pack the client NuGet package |
 
On pushes to `main`, CI publishes the image `ghcr.io/nitinx12/fleet-data-pipeline-api` and the client package to GitHub Packages.
 
### Layer colors
 
| Color | Class | Used for |
|---|---|---|
| blue | `src` | MySQL and MongoDB sources |
| orange | `bronze` | Landed tables and ingestion |
| purple | `silver` | Silver models |
| green | `gold` | Six dimensions, including `dim_date`, and three facts |
| teal | `mart` | Six BI marts, one reconciliation model and the publisher |
| amber | `bi` | Databricks Delta copy |
| pink | `ctrl` | Control, audit and excluded PII paths |
| light blue | `orch` | Airflow and Streamlit |
| gray | `infra` | Terraform Databricks platform provisioning |
| violet | `speed` | Kafka, Spark and `realtime.*` |
| indigo | `api` | .NET API and its consumers |

## Daily run

```mermaid
flowchart TD
  classDef orch fill:#e1f5fe,stroke:#0277bd,stroke-width:2px,color:#01579b
  classDef ctrl fill:#fce4ec,stroke:#c62828,stroke-width:2px,color:#b71c1c
  classDef bronze fill:#fff3e0,stroke:#ef6c00,stroke-width:2px,color:#e65100
  classDef silver fill:#f3e5f5,stroke:#6a1b9a,stroke-width:2px,color:#4a148c
  classDef gold fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px,color:#1b5e20
  classDef mart fill:#e0f7fa,stroke:#00838f,stroke-width:2px,color:#006064

  PF["preflight<br/>env, connectivity, contracts"]:::orch
  SB["start_batch"]:::ctrl

  subgraph INGEST["Ingestion: 12 tables"]
    M1["MySQL tier 1<br/>drivers, trucks, trailers,<br/>customers, routes, facilities"]:::bronze
    M2["MySQL tier 2-4<br/>loads, trips, fuel_purchases"]:::bronze
    MG["MongoDB tier 1<br/>delivery_events, maintenance_records,<br/>safety_incidents"]:::bronze
    M1 --> M2
  end

  ID["ingest_done<br/>assert 12 task rows"]:::ctrl

  subgraph DBT["dbt: run, then test, per stage"]
    S["silver"]:::silver --> G["gold<br/>dims, then facts"]:::gold --> M["marts"]:::mart
  end

  PUB["publish_marts<br/>5 approved marts to Databricks"]:::mart
  NS["notify_summary<br/>finish batch, send summary"]:::orch

  ANY(("any task<br/>fails")):::ctrl
  FAIL["on_dag_failure<br/>finish FAILED, pg_notify,<br/>redacted alert"]:::ctrl

  PF --> SB
  SB --> M1
  SB --> MG
  M2 --> ID
  MG --> ID
  ID --> S
  M --> PUB --> NS
  ANY -.-> FAIL
```

DAG file: `airflow/dags/fleet_dbt_daily.py`. Schedule: `0 2 * * *` in `Asia/Kolkata`; `catchup=False`, `max_active_runs=1`, 6-hour timeout. Ingest: 2 retries, 5–30 minute backoff, 45-minute timeout, pools `mysql_pool`/`mongo_pool`; dbt: no retries; publish: 1 retry after 10 minutes, 90-minute timeout. `on_dag_failure` closes the batch as `FAILED` and sends one redacted alert; the database trigger emits `pg_notify`.

## Key design decisions

dbt owns transformation and Python only moves data. Watermark lookback, one writer per layer, current-state SCD1 dimensions and a five-mart publication allowlist keep replay deterministic and PII out of Databricks. Full trade-offs: [design decisions](docs/DESIGN_DECISIONS.md); gold schema guide: [data modeling](docs/DATA-MODELING.md).

## Mart layer

| Mart | Grain | Published |
|---|---|---|
| `mart_sales_daily` | Load date × customer × route | Yes |
| `mart_equipment_utilization_daily` | Dispatch date × truck × trailer | Yes |
| `mart_delivery_performance_daily` | Scheduled date × facility × event type | Yes |
| `mart_driver_scorecard_monthly` | Month × driver | No — driver display name |
| `mart_customer_service_monthly` | Month × customer | Yes |
| `mart_truck_cost_monthly` | Month × truck | Yes |

`assert_marts_reconcile_to_facts` is the seventh model in `dbt/models/marts/`; it is a reconciliation table, not a BI mart.

## Business insights

Full analysis: [reports/INSIGHT.md](reports/INSIGHT.md). Charts and findings are regenerated from `gold` tables by `make report`. Figures come from a populated synthetic dataset behind the committed report artefacts; `make demo` loads only small `contracts/samples` fixtures and full `data/` extracts are not tracked.

| Question | Finding | Source |
| --- | --- | --- |
| Where is revenue concentrated? | First Group generated $9.14M (3.5% of load revenue); the top 10 customers generated 19.8%. | `reports/findings/01_revenue_concentration.json` |
| Where does service perform worst? | Atlanta Distribution Center had the lowest high-volume on-time rate at 53.4%. | `reports/findings/02_delivery_service.json` |
| Where is cost risk concentrated? | 170 safety incidents produced $2.65M in claims; 37.6% were preventable. | `reports/findings/05_safety.json` |
| Did the Kafka speed layer hold up? | 45 micro-batches drained 341,640 lifecycle events with 0 contract rejects; on-time share 55.7% matched gold. | `reports/findings/08_streaming.json` |

### Detailed insight: delivery on-time rate and detention cost

Overall on-time performance was **55.7%** across **170,820** delivery events, with estimated detention cost of **$19.5M** at $75/hour. Atlanta Distribution Center was the weakest high-volume facility at **53.4% on time** across 3,278 events and **$379K** estimated detention. First Group was the highest detention-cost customer at **$689K** across 6,002 events.

![Bar chart of on-time rate for the ten lowest-performing high-volume facilities](reports/img/02_delivery_service_on_time_by_facility.png)

![Bar chart of estimated detention cost for the top detention-cost customers](reports/img/02_delivery_service_detention_cost_by_customer.png)

**So what:** Low on-time rates and long dwells compound: missed appointments consume capacity, add detention charges, and weaken customer trust. Start with a root-cause review at Atlanta Distribution Center and First Group dwell limits, then track on-time rate and detention cost per customer after changes.

Source: `gold.fct_delivery_events` joined to `gold.dim_facilities` and `gold.dim_customers`; chart generated by `reports/scripts/02_delivery_service.py`.

### Detailed insight: Kafka speed layer held the contract end-to-end

A full fixture replay into `dev.fleet.delivery_events.v1` was consumed by Spark in **45 micro-batches**, landing **341,640** lifecycle rows (170,820 ARRIVED / 170,820 DEPARTED) with **0 contract rejects**. On-time share in `realtime.delivery_events_raw` was **55.7%**, matching gold. The watchdog peaked at **147,517** messages of backlog while draining (expected for a large replay at `maxOffsetsPerTrigger=10000`), and detention alerts settled at **147,978 RESOLVED / 370 OPEN**.

![Line chart of raw, window and alert row counts across stream micro-batches](reports/img/08_streaming_batch_throughput.png)

![Bar chart of accepted, late-dropped and contract-rejected share of micro-batch reads](reports/img/08_streaming_event_quality.png)

**So what:** Zero rejects and a balanced lifecycle split show the strict contract, producer and DLQ path stayed aligned under load. Treat lag as transient drain signal (not broker failure) until the watchdog returns `OK topic-high-low`; the OPEN detention alerts are the live operator queue.

Source: `audit.stream_health`, `realtime.*`, `control.stream`; chart generated by `reports/scripts/08_streaming.py`.

---

## Repository map

The Databricks platform objects (Unity Catalog catalog, `marts` schema, SQL warehouse and BI grants) are provisioned by Terraform; see [infrastructure/README.md](infrastructure/README.md).

<details>
<summary>Repo Tree</summary>

```text
├── AGENTS.md / CLAUDE.md                   # agent rules and Claude-specific notes
├── CHANGELOG.md                            # Keep a Changelog release history
├── Makefile                                # single entry point; run make help
├── app.py / index.html                     # Streamlit host and project site
├── pyproject.toml / uv.lock                # dependencies, pytest and Ruff config
├── requirements.txt                        # Streamlit runtime dependencies
├── .env.example                            # every config knob, placeholders only
├── .githooks/                              # commit-msg and pre-push guards
├── .streamlit/                             # Streamlit config (secrets template; secrets.toml ignored)
├── site/                                   # project-site facts and scripts
│   ├── facts.json                          # generated site facts with provenance
│   └── scripts/                            # site render/check/facts + embedded audit JSON
├── api/                                    # read-only .NET 8 API (Npgsql, Swagger, Dockerfile, tests)
│   ├── Dockerfile                          # multi-stage non-root API image
│   ├── Fleet.DataPipeline.Api.sln          # API, client and test projects
│   ├── Fleet.DataPipeline.Api/             # minimal API endpoints and read-only repository
│   ├── Fleet.DataPipeline.Api.Tests/       # xUnit endpoint, query, client and optional DB tests
│   └── client/                             # Fleet.DataPipeline.Client NuGet library
├── dashboard/                              # read-only batch-health dashboard
│   ├── app.py                              # navigation shell; pages receive DataFrames
│   ├── contracts/views.yml                 # allowlisted views, columns and TTLs
│   ├── data/                               # registry, engine, fail-closed reader and guard
│   ├── domain/                             # pure status and trust-score logic
│   ├── helpers/                            # layout, KPI, badge and Plotly chart helpers
│   ├── pages/control/batch_state.py        # implemented Control page
│   ├── fixtures/                           # demo-mode CSV snapshots
│   └── tests/                              # dashboard unit + AppTest smoke tests
├── assets/                                 # logo and committed screenshots
│   ├── logo/
│   └── screenshots/pipeline_flow.svg
├── contracts/                              # source-of-truth schemas: 12 sources, 1 stream, samples
├── scripts/                                # runnable pipeline steps
│   ├── ingestion.py                        # MySQL + MongoDB → bronze, watermarks, audit
│   ├── run_dbt.py                          # dbt runner + audit artifact loader
│   ├── publish_marts.py                    # approved Postgres marts → Databricks
│   ├── run_notebooks.py                    # reproducible notebook runner
│   └── stream_*.py                         # thin Kafka/Spark/stream-admin launchers
├── utils/                                  # shared plumbing: config, connections, audit, logger
│
├── dbt/                                    # transformation layer
│   ├── models/                             # silver (12), gold (9), marts (7)
│   ├── macros/                             # cleaning, incremental, gold and mart helpers
│   └── tests/generic/silver/               # project-specific generic tests
│
├── sql/
│   ├── scripts/                            # bootstrap 01..09 applied by make db-init
│   └── metadata/                           # read-only inspection queries
│
├── airflow/                                # orchestration stack (Dockerfile, compose, README)
│   ├── dags/                               # fleet_dbt_daily, fleet_report_weekly, fleet_watchdog
│   ├── helpers/                            # preflight, callbacks, notify, templates
│   └── tests/                              # DAG unit tests
│
├── kafka/                                  # opt-in speed layer: contract, package, image, tests
│   ├── fleet_stream/                       # producer, Spark job, admin and monitor modules
│   ├── Dockerfile/compose.yml              # streaming image and `streaming` profile
│   └── README.md                           # runbook for replay, health and reset
│
├── docs/                                   # DBT.md, DATA-MODELING.md, TESTING.md
├── tests/                                  # unit / integration / smoke
├── helpers/                                # shell utilities (health, backup, logs, env protection)
└── notebooks/                              # EDA notebooks
```

</details>

## Run the fixture pipeline

On a laptop, start Docker with the Compose plugin and install GNU Make, Bash, [uv](https://docs.astral.sh/uv/getting-started/installation/) and the PostgreSQL client (psql). On Windows, run the commands in a Bash environment such as WSL. In GitHub Codespaces, open the repository and wait for the dev container setup to finish. Codespaces usage is subject to your included quota.

Run from the repository root in either environment.

```bash
make demo-local
make demo-down  # Stop Postgres when finished and keep the demo data.
```

The demo loads bundled fixtures into PostgreSQL and builds the dbt models and marts. It uses a dedicated PostgreSQL 16 container on loopback port 55432 with a password generated on first run. Keep the generated password file at `.devcontainer/.demo-state/postgres-password` with the demo database volume. The demo needs no `.env` or cloud credentials. For a busy port, add `DEMO_PG_PORT=55433` to both commands.

## Makefile

`make help` is the authoritative target list. Full list: [Make targets](docs/MAKEFILE.md). Configuration: `ENV=dev|ci|prod`, `SELECT=<dbt selector>`, `EXCLUDE=<resource type>`, `CONFIRM=yes`, `V=1`, `DASHBOARD_DEMO=1`.

<details>
<summary>Common commands</summary>

```bash
# Setup and local checks
make install                                                    # create/update .venv from uv.lock
make check-tools                                                # verify bash, uv and awk
make env-check                                                  # verify required environment variables
make contracts-check                                            # validate contract index and dbt bronze sources
make lint-fast                                                  # Ruff lint and format check
make py-test                                                    # run Python test suite
make verify                                                     # lint-fast + py-test; aliases: make ci, make check

# Zero-credential fixture demo in fleet_dev
make demo                                                       # build fixture demo in fleet_dev

# Warehouse bootstrap and ingestion
make db-init CONFIRM=yes                                        # create database and apply bootstrap scripts
make ingest ENV=dev                                             # load MySQL/Mongo sources into bronze

# dbt
make dbt-deps                                                   # install dbt packages
make dbt-parse ENV=dev                                          # parse dbt project
make dbt-build ENV=dev                                          # run dbt models and tests
make dbt-test ENV=dev                                           # run dbt tests
make dbt-docs ENV=dev                                           # generate dbt docs
make dbt-build ENV=dev SELECT=my_model+                         # build selected model and downstream

# One layer at a time
make dbt-silver ENV=dev && make dbt-silver-tests ENV=dev        # run and test silver
make dbt-gold ENV=dev && make dbt-gold-tests ENV=dev            # run and test gold
make dbt-marts ENV=dev && make dbt-marts-tests ENV=dev          # run and test marts

# Publishing and Airflow
make publish-marts ENV=dev                                      # publish approved marts to Databricks
make airflow-test                                               # run Airflow orchestration tests
make airflow-up                                                 # start local Airflow stack
make airflow-down                                               # stop local Airflow stack

# Streamlit project site and read-only dashboard
make streamlit                                                  # serve app.py with the live audit panel
make dashboard                                                  # serve dashboard/app.py with read-only credentials
DASHBOARD_DEMO=1 make dashboard                                 # serve the dashboard from bundled fixtures
make dashboard-test                                             # run dashboard unit + AppTest smoke tests
make ask-eval                                                   # optional live-model golden questions; not CI

# Opt-in Kafka speed layer
make stream-up                                                  # start Kafka, topics, registry and supervised job
make stream-produce                                             # replay fixture or live delivery_events
make stream-status                                              # show registration and latest health evidence
make stream-monitor                                             # probe Kafka lag and freshness once
make stream-reconcile BATCH_ID=42                               # compare realtime with gold observationally
make stream-demo                                                # zero-credential fixture replay into fleet_dev
make stream-reset CONFIRM=yes                                   # drop checkpoints and truncate realtime only
make stream-test                                                # run broker-free streaming unit tests

# Reports and cleanup
make report                                                     # build charts and findings JSON
make report-clean                                               # remove generated report artifacts
make clean                                                      # remove caches and generated output
```

</details>

## Read-only data pipeline API

`api/` hosts an ASP.NET Core .NET 8 service that only reads from the warehouse. It uses Npgsql with `default_transaction_read_only=on` and `SET TRANSACTION READ ONLY` on every request, explicit parameterised queries, fixed sort whitelists, pagination (`page` >= 1, `pageSize` 1–200) and `decimal` for all monetary columns. Swagger is available at `/swagger`, and `/` redirects to `/swagger` in Development. Warehouse failures return a generic 503 body while the full exception is logged on the server.

| Endpoint | Source | Notes |
|---|---|---|
| `/health` | `SELECT 1` | `200 {"status":"healthy"}`; `503 {"status":"unhealthy"}` when the warehouse is unreachable |
| `/marts/truck-cost-monthly` | `<FLEET_MARTS_SCHEMA>.mart_truck_cost_monthly` | Filters: `monthKey`, `truckKey`, `truckId`, `monthStartDateFrom`, `sort` (`month_desc`, `cost_desc`, `truck_asc`) |
| `/pipeline/runs` | `audit.v_batch_summary` | Filters: `pipelineName`, `status`, `sort` (`started_desc`, `started_asc`, `batch_desc`); excludes `error_message` and `triggered_by` |

Configuration comes from environment variables only:

| Variable | Purpose | Default |
|---|---|---|
| `FLEET_DB_CONNECTION` | Full Npgsql connection string; read-only options are enforced on top | unset |
| `PG_HOST`, `PG_PORT`, `PG_USER`, `PG_PASSWORD`, `PG_DBNAME` | Connection parts used when `FLEET_DB_CONNECTION` is unset | `localhost`, `5432`, `postgres`, empty, `fleet_warehouse` |
| `FLEET_MARTS_SCHEMA` | Validated plain SQL identifier for the marts schema | `marts` |

The defaults target the governed warehouse (`fleet_warehouse` with `marts` and `audit` schemas). For a prefixed CI or demo build, set `PG_*` to that database and `FLEET_MARTS_SCHEMA` to its prefixed marts schema (for example `ci_demo_marts`). No PII columns or write endpoints are exposed.

### Local API setup

1. Install the .NET 8 SDK and start PostgreSQL. A local PostgreSQL 18 server listening on `localhost:5432` hosts `fleet_warehouse` with the populated `marts` and `audit` schemas; `make demo-local` is an alternative Docker fixture on port 55432.
2. Copy `.env.example` to `.env` and set `PG_HOST`, `PG_PORT`, `PG_USER`, `PG_PASSWORD` and `PG_DBNAME` to match that server. The API reads environment variables only; `make api-run` exports the `PG_*` and `FLEET_MARTS_SCHEMA` values from `.env` (via `-include .env` in the Makefile) so Npgsql gets the password required by SCRAM-SHA-256 authentication. If you launch with `dotnet run` or Docker instead of Make, pass those variables explicitly (see the `docker run` example below).
3. Check the environment and the two source objects before starting the API:

```bash
make env-check
PGPASSWORD="<PG_PASSWORD>" psql -h "$PG_HOST" -p "$PG_PORT" -U "$PG_USER" -d "$PG_DBNAME" \
  -c "SELECT count(*) FROM marts.mart_truck_cost_monthly;" \
  -c "SELECT count(*) FROM audit.v_batch_summary;"
```

4. Start and verify the API:

```bash
make api-run
curl -i http://localhost:8080/health
curl -i http://localhost:8080/marts/truck-cost-monthly?page=1\&pageSize=2
curl -i http://localhost:8080/pipeline/runs?page=1\&pageSize=2
```

`GET /` redirects (302) to `/swagger` in Development. `/health` returns `200 {"status":"healthy"}` when the warehouse is reachable and `503 {"status":"unhealthy"}` otherwise. Any warehouse error is logged with its full exception on the server, while HTTP responses stay free of internal details.

The `Fleet.DataPipeline.Client` NuGet library (`client/`, version `0.1.0`) wraps the three endpoints with typed responses and `decimal` money. Build, test and run locally:

```bash
make api-build                 # restore and build the .NET solution
make api-test                  # run the .NET unit/endpoint/client tests
make api-test-integration      # optional warehouse-backed check
make api-pack                  # pack Fleet.DataPipeline.Client 0.1.0 into artifacts/
make api-docker-build          # build the non-root API image locally
make api-run                   # serve the API on port 8080
docker run --rm -p 8080:8080 -e PG_HOST -e PG_PORT -e PG_USER -e PG_PASSWORD -e PG_DBNAME -e FLEET_MARTS_SCHEMA fleet-data-pipeline-api:local
```

The `api-build-test` and `api-publish` jobs in `.github/workflows/ci.yml` build, test and pack the client on pull requests; pushes to `main` publish `ghcr.io/nitinx12/fleet-data-pipeline-api:0.1.0` (plus an immutable `sha-<commit>` tag) and the `0.1.0` package to GitHub Packages.

## Author, contact and license

Nitin — [GitHub @Nitinx12](https://github.com/Nitinx12) · nitin321x@gmail.com

Released under the [MIT License](LICENSE).
