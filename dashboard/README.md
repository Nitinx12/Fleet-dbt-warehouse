# Fleet Warehouse Dashboard

A read-only Streamlit + Plotly dashboard for pipeline health. It reads only allowlisted aggregate views through `dashboard/contracts/views.yml`; it never writes to the warehouse and never gates the daily batch.

## What it answers

| Page | Schema / View | Question | State |
|---|---|---|---|
| Control > Overview | `audit.v_batch_summary` + DQ/recon views | Can we trust the marts right now? | Implemented |
| Control > Batch state | `control.v_batch_current` | What ran last, did it succeed and is it fresh? | Implemented |
| Control > Watermark lag | `control.v_watermark_lag` | Which incremental sources are behind? | Implemented |
| Control > Watermark history | `control.v_watermark_history_recent` | Did watermarks advance or reset? | Implemented |
| Audit > dbt tests by run | `audit.v_data_quality_results` | Are tests passing by run? | Implemented |
| Audit > Failing tests now | `audit.v_data_quality_results` | Which checks need attention now? | Implemented |
| Audit > Reconciliation | `audit.v_reconciliation_latest` | Do source/target counts reconcile? | Implemented |
| Audit > Task durations | `audit.v_task_durations` | Which tasks are slow? | Implemented |
| Audit > Recent errors | `audit.v_errors_recent` | What failed recently? | Implemented |
| Realtime > Stream health | `audit.v_stream_health_latest/history` | Is the stream healthy now? | Implemented (replay in demo) |
| Realtime > Throughput | `audit.v_stream_health_history` | How much data is flowing? | Implemented (replay in demo) |
| Realtime > Event quality | `audit.v_stream_health_history` | Is quality drifting? | Implemented (replay in demo) |
| Realtime > Open alerts | `realtime.v_alerts_open` | Which detention alerts are open? | Implemented (replay in demo) |

## Design system

- **Tokens**: `helpers/theme.py` defines semantic status/layer/accent tokens and Okabe-Ito categorical sequence. Pages do not use raw hex.
- **Status**: color + text/icon label (`✔ OK`, `▲ WARN`, `✖ FAIL`, `– N/A`); never color alone.
- **Plotly template**: registered once as `fleet`, transparent background, light gridlines, top legend, consistent heights (320/240), formatted hover templates.
- **Filters**: sidebar filters in `helpers/filters.py`; applied to DataFrames after read. Only rendered when column exists. State is mirrored to `st.query_params`; Reset filters clears page-prefixed keys. Pure `apply_filters(frame, state)` is unit-tested.
- **Page scaffold**: header + "Data as of IST · cache 60s" + freshness badge, KPI row, primary chart(s), detail table, collapsible "How to read this". Empty and error states are distinct and safe.
- **Time**: compute in UTC, display in IST (`Asia/Kolkata`) via `helpers/layout.format_ist`.

## Run it

Dependencies come from the repo-root `requirements.txt` (`streamlit`, `pandas`, `sqlalchemy`, `psycopg2-binary`, `plotly`).

```bash
make dashboard                        # live mode: read-only Postgres credentials
DASHBOARD_DEMO=1 make dashboard       # demo mode: bundled fixture snapshots
make dashboard-test                   # unit tests + AppTest smoke
```

Demo mode needs no database and no secrets. Realtime pages are labeled "Replay of recorded events, not live" in demo mode.

### Secrets and database role

`.streamlit/secrets.toml` at the repo root is gitignored. Use the `dashboard_ro` role created by `sql/scripts/09_dashboard_views.sql` and `10_dashboard_views.sql` - never the pipeline's write credentials.

```toml
[postgres]
host = "..."
port = 5432
dbname = "..."
user = "dashboard_ro"
password = "..."
```

Template: `.streamlit/secrets.toml.example`. Missing secrets show a safe error state; demo mode bypasses them.

## Structure

```text
dashboard/
├── app.py                  # navigation shell only; no SQL
├── config.py               # TTLs, IST display, thresholds, trust weights
├── contracts/views.yml     # allowlisted views, columns, types, TTL
├── data/                   # registry, engine, fail-closed reader, guard
├── domain/                 # pure status and trust-score logic
├── helpers/                # theme, layout, filters, format, badges, charts, kpi
├── pages/control/          # overview, batch_state, watermark_lag, watermark_history
├── pages/audit/            # dbt_tests, failing_tests, reconciliation, task_durations, errors
├── pages/realtime/         # stream_health, throughput, event_quality, detention_alerts
├── fixtures/               # per-view CSV snapshots for demo mode
├── tests/                  # registry, guard, filters, theme/format, trust, smoke
└── requirements.txt        # empty placeholder; deps come from repo root
```

## Views

| Schema | View | Contract | Notes |
|---|---|---|---|
| `control` | `v_batch_current` | yes | latest batch per pipeline |
| `control` | `v_watermark_lag` | yes | active incremental watermark lag/status |
| `control` | `v_watermark_history_recent` | yes | recent watermark advance/reset |
| `audit` | `v_batch_summary` | yes | batch with task/dbt/DQ/recon counts |
| `audit` | `v_dbt_results` | yes | dbt node results |
| `audit` | `v_data_quality_results` | yes | DQ outcomes |
| `audit` | `v_reconciliation_latest` | yes | latest reconciliation per target |
| `audit` | `v_task_durations` | yes | task timing/Gantt |
| `audit` | `v_errors_recent` | yes | redacted recent errors |
| `audit` | `v_stream_health_latest` | yes | latest stream health per stream (TTL 10s) |
| `audit` | `v_stream_health_history` | yes | stream health history (TTL 10s) |
| `realtime` | `v_alerts_open` | yes | recent detention alerts (TTL 10s) |

SQL grants are in `sql/scripts/09_dashboard_views.sql` and `10_dashboard_views.sql`. Every view is allowlisted in `contracts/views.yml`.

## Rules

- **Views only.** `data/registry.py` loads `contracts/views.yml`; anything not listed is rejected before SQL runs.
- **Least privilege.** `dashboard_ro` has `SELECT` only on allowlisted views.
- **Fail closed.** Missing columns, type drift, absent secrets or failed reads show a safe error state, never a stack trace.
- **No PII.** No bronze/silver/mart/source rows. Error messages are redacted in views; UI shows statuses/counts/timings.
- **Observer only.** Dashboard is not an Airflow task and nothing downstream depends on it.

## Refresh

| Data | Cache TTL | Mechanism |
|---|---|---|
| Control/Audit views | 60 s | `st.cache_data` + sidebar **Refresh now** |
| Realtime views | 10 s | `st.cache_data` TTL from contract; stream health page can auto-refresh via `st.fragment(run_every="10s")` with pause toggle |

## Add a page

1. Add or extend a view in `sql/scripts/` (new numbered file; do not edit applied scripts) and grant to `dashboard_ro`.
2. Declare the view and its exact columns/types in `contracts/views.yml`.
3. Add a fixture snapshot named `<schema>__<view>.csv` under `fixtures/`.
4. Create `pages/<schema>/<name>.py` with `VIEW` and `render(frame)`; put shared code in `helpers/` or `domain/`.
5. Register the module in `SECTIONS` in `app.py` and add/extend tests under `tests/`.

## Commands

| Command | Purpose |
|---|---|
| `make dashboard` | Serve dashboard on port 8501 with live credentials |
| `DASHBOARD_DEMO=1 make dashboard` | Serve from bundled fixtures |
| `make dashboard-test` | Run dashboard unit + AppTest smoke tests |
| `make dashboard-check` | Alias for `dashboard-test` |
