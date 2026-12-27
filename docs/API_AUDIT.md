# Fleet.DataPipeline.Api audit (Phase 0)

Baseline on `main` (0915418), .NET SDK 8.0.428, before any change:

| Command | Result |
|---|---|
| `make env-check` | pass (`env OK: all required variables set`) |
| `make api-build` | pass, 0 warnings/errors |
| `make api-test` | pass, 52 passed / 0 failed / 0 skipped |
| `make api-test-integration` | pass, 52 passed / 0 failed / 0 skipped (`FLEET_API_INTEGRATION=1`, local warehouse reachable) |

Only SDK 8.0.428 was installed locally; a .NET 10 SDK (10.0.405) was installed to a
temp directory for Phase 1 verification. Code was trusted over `docs/API.md` where they differ.

Status key: **done** = implemented and tested, **partly** = implemented without required
test or with a gap, **missing** = not implemented.

## Phase 1 — .NET 10

| Item | Status | Evidence |
|---|---|---|
| Target frameworks net10 | missing | `api/Fleet.DataPipeline.Api/Fleet.DataPipeline.Api.csproj:4`, tests `:4`, client `:4` all `net8.0` |
| `global.json` | missing | no `global.json` in repo |
| NuGet packages for net10 | missing | Api csproj:15-16 Npgsql 8.0.9, Swashbuckle 6.9.0; Tests csproj:13-16 Mvc.Testing 8.0.11, Test.Sdk 17.12.1, xunit 2.9.3 |
| Dockerfile images | missing | `api/Dockerfile:2,13` sdk/aspnet `8.0` |
| CI dotnet version | missing | `.github/workflows/ci.yml:53` `DOTNET_VERSION: "8.0.x"` |
| Makefile SDK message | missing | `Makefile:460` "Install the .NET 8 SDK" |
| Docker build / OpenAPI routes | partly | existing route test `EndpointTests.cs:155-166` covers health/marts/pipeline only |

## Phase 2 — Correctness

| Item | Status | Evidence |
|---|---|---|
| Stable paging unique tie-breaker | partly | `MartQueryBuilder.cs:49-51` sorts end `truck_key`/`month_key` (grain month×truck, `dbt/models/marts/mart_truck_cost_monthly.sql:16,134`); `PipelineRunQueryBuilder.cs:37-39` ends `batch_id`. No tied-values paging test (each row exactly once across pages) |
| COUNT+SELECT one `REPEATABLE READ, READ ONLY` tx | partly | same connection/tx for both (`NpgsqlReadOnlyRepository.cs:58-83,95-121`), `SET TRANSACTION READ ONLY` at `:129`, but default isolation (READ COMMITTED) at `:128`; no isolation test |
| Page overflow 400/empty, never 500/503 | partly | `Pagination.Offset` (`NpgsqlReadOnlyRepository.cs:282-293`) uses `long` and throws `ArgumentException` past `int.MaxValue`; no endpoint test for `page=2147483647&pageSize=200` |
| Invalid `monthKey` (202513) → 400 | missing | `MartQueryBuilder.cs:16-20` binds any int; no YYYYMM/month validation anywhere |
| Error mapping 400/503/generic 500 | partly | `Program.cs:70-78,97-105` maps ArgumentException→400, Npgsql/InvalidOperation/Timeout→503; no generic catch/exception handler, so programming errors rely on framework default (and may surface detail in Development); test at `EndpointTests.cs:133-152` covers 503 leak only |

## Phase 3 — Security

| Item | Status | Evidence |
|---|---|---|
| `fleet_api_ro` role SQL script | missing | no match for `fleet_api_ro` in repo |
| dbt `grants` SELECT on mart | missing | no `grants:` in `dbt/`; `mart_truck_cost_monthly.sql:1-13` config has no grants |
| API key `X-Api-Key` / `FLEET_API_KEY`, constant-time, fail-closed outside Development | missing | no match in `api/`; `Program.cs` has no auth middleware |
| Swagger only in Development | missing | `Program.cs:28-29` unconditional `UseSwagger/UseSwaggerUI` (root redirect at :31-35 is conditional) |
| Rate limiting → 429, configurable | missing | no `RateLimiter` in `api/`; `appsettings.json` has only Logging/AllowedHosts |
| Configurable DB command timeout | missing | hardcoded `CommandTimeout = 15` (`NpgsqlReadOnlyRepository.cs:44,70,108,131,145`; `DatabaseOptions.cs:53`) |
| HTTPS documented at proxy/host | missing | `docs/API.md` has no HTTPS/reverse-proxy section |

## Phase 4 — Health and observability

| Item | Status | Evidence |
|---|---|---|
| `/health` unchanged | done | `Program.cs:37-57`, test `EndpointTests.cs:24-45` |
| `/health/ready` both objects readable | missing | no route in `Program.cs`; repository has only `CheckHealthAsync` (`IPipelineReadRepository.cs:9`) |
| `/pipeline/freshness` (last run, age h, `isStale`, default 26h) | missing | no route; no freshness config |
| Structured logs requestId/route/status/duration | missing | only error logs (`Program.cs:50,76,103`); no request-logging middleware |
| OpenTelemetry metrics only with exporter endpoint | missing | no OpenTelemetry package/reference in `api/` |

## Phase 5 — Features

| Item | Status | Evidence |
|---|---|---|
| `monthStartDateTo` inclusive, From>To → 400 | missing | `TruckCostMonthly.cs:51-58` has only `MonthStartDateFrom`; no range check |
| `GET /pipeline/runs/{id}` 404 | missing (feasible) | `audit.v_batch_summary` is one row per batch (`sql/scripts/06_audit_relationships.sql:184-241`, `batch_id` at :185), so a unique run id exists |
| `GET /marts/truck-cost-monthly/summary` SUM/COUNT only | missing | no route; additive columns documented at `mart_truck_cost_monthly.sql:23-24` |
| `GET /marts/truck-cost-monthly/export.csv` ≤10000 rows, 400 if more, CSV/formula escaping | missing | no route/client method |
| Client methods for new endpoints + API key, version bump | missing | `FleetDataPipelineClient.cs` has health/marts/runs only; client csproj `Version 0.1.0`; no API-key support |
| Tests per new endpoint (success/empty/invalid/auth/client) | missing | `ClientTests.cs`, `EndpointTests.cs` cover only the three existing routes |

## Notes

- Existing compatibility surface to preserve: routes `/health`,
  `/marts/truck-cost-monthly`, `/pipeline/runs`, paged envelope
  (`PagedResult.cs`), non-PII column lists (`NpgsqlReadOnlyRepository.cs:19-37`
  excludes `dim_hash`, `error_message`, `triggered_by`).
- Client package currently targets only `net8.0`; Phase 1 keeps that target and
  adds `net10.0` rather than removing it.
