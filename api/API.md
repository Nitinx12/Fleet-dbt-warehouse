# Read-only data pipeline API

A .NET 10 ASP.NET Core service exposing read-only warehouse views over HTTP: monthly truck cost marts and daily pipeline run summaries. Full quick start: [README](../README.md#read-only-data-pipeline-api).

## Where it fits

```mermaid
flowchart LR
  classDef src fill:#e3f2fd,stroke:#1565c0,stroke-width:2px,color:#0d47a1
  classDef etl fill:#fff3e0,stroke:#ef6c00,stroke-width:2px,color:#e65100
  classDef mart fill:#e0f7fa,stroke:#00838f,stroke-width:2px,color:#006064
  classDef ctrl fill:#fce4ec,stroke:#c62828,stroke-width:2px,color:#b71c1c
  classDef api fill:#e1f5fe,stroke:#0277bd,stroke-width:3px,color:#01579b
  classDef consumer fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px,color:#1b5e20

  SRC[("MySQL + MongoDB")]:::src --> ETL["dlt → bronze → dbt"]:::etl
  ETL --> MART[("marts.mart_truck_cost_monthly")]:::mart
  CTRL["Airflow control + audit"]:::ctrl --> AUDIT[("audit.v_batch_summary")]:::ctrl
  MART --> API["Fleet.DataPipeline.Api<br/>GET only, read-only"]:::api
  AUDIT --> API
  API --> CLIENT["curl / PowerShell / .NET client"]:::consumer
```

It reads `marts.mart_truck_cost_monthly` ([model](../dbt/models/marts/mart_truck_cost_monthly.sql)) and `audit.v_batch_summary` ([view](../sql/scripts/06_audit_relationships.sql)). It never writes, transforms, or publishes; Databricks is a separate sync target.

## Endpoints

| Route | Purpose | Responses |
|---|---|---|
| `/` | Redirect to `/swagger` in Development | `302 Location: /swagger`; `404` elsewhere |
| `/swagger`, `/swagger/v1/swagger.json` | OpenAPI spec/UI (Development only) | `200` |
| `/health` | Liveness (no API key) | `200 {"status":"healthy"}`; `503` |
| `/health/ready` | Reads both required objects | `200 {"status":"ready"}`; `503` |
| `/marts/truck-cost-monthly` | Paginated truck cost mart rows | `200 PagedResult<TruckCostMonthly>`; `400/401/429/503` |
| `/marts/truck-cost-monthly/summary` | Monthly totals (SUM/COUNT only) | `200 TruckCostMonthlySummary[]`; `400/401/429/503` |
| `/marts/truck-cost-monthly/export.csv` | CSV export (same filters, max 10,000 rows) | `200 text/csv`; `400/401/429/503` |
| `/pipeline/runs` | Paginated batch summaries | `200 PagedResult<PipelineRun>`; `400/401/429/503` |
| `/pipeline/runs/{id}` | One batch by `batch_id` | `200 PipelineRun`; `401/404/429/503` |
| `/pipeline/freshness` | Last successful run age (`isStale` can be true) | `200 PipelineFreshness`; `401/429/503` |

GET only (other methods return `405`). Collection responses use `{ items, page, pageSize, totalCount, totalPages }`; `totalPages` is `0` when empty. All money is `decimal`; `dimHash`, `error_message`, and `triggered_by` are excluded.

| `/marts/truck-cost-monthly` | Default | `/pipeline/runs` | Default |
|---|---|---|---|
| `monthKey` (int `YYYYMM`, or `-1`) | none | `pipelineName` (<= 128 chars) | none |
| `truckKey`, `truckId` (<= 128 chars) | none | `status` (<= 32 chars) | none |
| `monthStartDateFrom` / `monthStartDateTo` (`yyyy-MM-dd`, inclusive) | none | `sort`: `started_desc`, `started_asc`, `batch_desc` | `started_desc` |
| `sort`: `month_desc`, `cost_desc`, `truck_asc` | `month_desc` | `page` >= 1 | `1` |
| `page` >= 1, `pageSize` 1–200 | `1`, `50` | `pageSize` 1–200 | `50` |

## How it works

```mermaid
flowchart TD
  classDef req fill:#e1f5fe,stroke:#0277bd,stroke-width:2px,color:#01579b
  classDef guard fill:#fff3e0,stroke:#ef6c00,stroke-width:2px,color:#e65100
  classDef db fill:#e0f7fa,stroke:#00838f,stroke-width:2px,color:#006064
  classDef ok fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px,color:#1b5e20
  classDef bad fill:#fce4ec,stroke:#c62828,stroke-width:2px,color:#b71c1c

  REQ["GET /health or data endpoint"]:::req --> VAL["Validate pagination, sort whitelist, filter length"]:::guard
  VAL -- invalid --> BAD["400 generic validation message"]:::bad
  VAL -- valid --> TX["SET TRANSACTION READ ONLY<br/>parameterised COUNT + SELECT"]:::db
  TX -- success --> OK["200 JSON"]:::ok
  TX -- "Npgsql / timeout error" --> ERR["503 generic body<br/>full exception logged as LogError"]:::bad
```

- `DatabaseOptions` validates `FLEET_MARTS_SCHEMA` as a plain SQL identifier and forces `default_transaction_read_only=on` and `IncludeErrorDetail=false` onto every connection string.
- `NpgsqlReadOnlyRepository` runs `SET TRANSACTION READ ONLY` and typed `NpgsqlParameter` queries with fixed column lists; sort keys come only from `switch` whitelists.
- `ArgumentException` returns `400`; `NpgsqlException`, `InvalidOperationException`, and `TimeoutException` return `503` with no internal details. The full exception and stack trace go to the server log.
- `/health` checks connectivity only, not mart freshness or row counts.

## TLS / HTTPS

The API key travels in a header, so terminate TLS at the reverse proxy or host
in front of the API and forward only to the API's HTTP port on a private
network. Do not expose the plain HTTP port publicly. When a proxy is used,
trust forwarded headers only from that proxy.

## Configuration

Environment variables only; `.env` is read by the Makefile and exported to `make api-run`, not by the API directly.

| Variable | Default | Purpose |
|---|---|---|
| `FLEET_DB_CONNECTION` | unset | Full Npgsql connection string (read-only options still enforced) |
| `PG_HOST`, `PG_PORT`, `PG_USER`, `PG_PASSWORD`, `PG_DBNAME` | `localhost`, `5432`, `postgres`, empty, `fleet_warehouse` | Connection parts when the full string is unset |
| `FLEET_MARTS_SCHEMA` | `marts` | Validated marts schema name; set to the prefixed schema for CI/demo builds |
| `FLEET_API_KEY` | unset | Required outside Development; send it as the `X-Api-Key` header |
| `ASPNETCORE_ENVIRONMENT` | hosting default | `Development` enables the `/` → `/swagger` redirect |

On Windows, the Makefile falls back to `C:\Program Files\dotnet\dotnet.exe` if `dotnet` is missing from `PATH`.

## How to use

```bash
cp .env.example .env          # set PG_HOST, PG_PORT, PG_USER, PG_PASSWORD, PG_DBNAME
make env-check
make api-run                  # builds and serves http://localhost:8080
```

```bash
curl -i http://localhost:8080/health
curl -i 'http://localhost:8080/marts/truck-cost-monthly?page=1&pageSize=20&sort=cost_desc'
curl -i 'http://localhost:8080/marts/truck-cost-monthly?monthKey=202501&truckId=TRK00013'
curl -i 'http://localhost:8080/pipeline/runs?pipelineName=fleet_daily&status=SUCCEEDED'
```

.NET client (`Fleet.DataPipeline.Client` `0.2.0`, [client README](client/Fleet.DataPipeline.Client/README.md)):

```csharp
using var http = new HttpClient { BaseAddress = new Uri("http://localhost:8080") };
var client = new FleetDataPipelineClient(http);
var health = await client.GetHealthAsync();
var costs = await client.GetTruckCostMonthlyAsync(new TruckCostQuery(MonthKey: 202501, PageSize: 20));
var runs = await client.GetPipelineRunsAsync(new PipelineRunQuery(Status: "SUCCEEDED"));
```

Other targets: `make api-build`, `make api-test`, `make api-test-integration` (real warehouse checks via `FLEET_API_INTEGRATION=1`), `make api-pack`, `make api-docker-build` ([Dockerfile](Dockerfile), non-root on port `8080`). CI jobs `api-build-test` and `api-publish` live in [ci.yml](../.github/workflows/ci.yml).

### Upgrade notes (0.1.0 -> 0.2.0)

- Install .NET 10 SDK (or use the Docker image). Client package targets `net8.0;net10.0`.
- Set `FLEET_API_KEY` and send `X-Api-Key` on requests (except `/health`). The API fails closed outside Development when the key is missing.
- Swagger is Development-only; the CI smoke container runs with `ASPNETCORE_ENVIRONMENT=Development`.
- New env vars: `FLEET_API_RATE_LIMIT_PER_MINUTE`, `FLEET_API_DB_COMMAND_TIMEOUT_SECONDS`, `FLEET_API_FRESHNESS_PIPELINE_NAME`, `FLEET_API_FRESHNESS_MAX_AGE_HOURS`, `OTEL_EXPORTER_OTLP_ENDPOINT`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `503` + `No password has been provided ... SASL/SCRAM-SHA-256` in server log | Pass `PG_PASSWORD` via `make api-run` or explicit env vars |
| `503` + `42P01`/`3D000` in server log | Check `PG_DBNAME` and `FLEET_MARTS_SCHEMA` against the loaded warehouse |
| `200` with `items: []` | Filters matched no rows or warehouse tables are empty; verify with `psql` |
| `'dotnet' not found` | Install .NET 8 SDK / check `PATH` (Windows Makefile has a fallback) |
| Windows build `MSB3021` file lock | Stop the running `make api-run` before rebuilding |

Related: [docs/MAKEFILE.md](../docs/MAKEFILE.md) · [docs/DATA_QUALITY.md](../docs/DATA_QUALITY.md) · [ARCHITECTURE.md](../ARCHITECTURE.md)
