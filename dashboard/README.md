# Fleet Warehouse Dashboard

<p align="center">
  <img src="assets/logo/dashboard_logo_1.png" alt="Fleet Warehouse Dashboard logo" width="240" />
</p>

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
| Ask > Ask the pipeline | the 12 allowlisted views | What can I ask about pipeline health? | Implemented |

## Design system

- **Tokens**: `helpers/theme.py` is the only source of color, type scale and spacing. Both dark and light sets are tested for contrast; pages use token names, never raw hex.
- **Typography**: self-hosted Inter for UI and JetBrains Mono for numbers, under `assets/fonts/` with OFL licenses. `helpers/style.py` injects one stylesheet with base64 font faces; `.streamlit/config.toml` sets the matching Streamlit theme.
- **Status**: color + text/icon label (`✔ OK`, `▲ WARN`, `✖ FAIL`, `– N/A`); never color alone. A pulsing dot appears only for a real LIVE state and respects `prefers-reduced-motion`.
- **Components**: `helpers/components.py` owns the header bar, status pill, section card, empty/error states, skeleton loader and activity feed; `components/kpi.py` owns the shared KPI grid, card, delta chip and inline trend. Every data-derived HTML value is escaped.
- **Charts**: Plotly template `fleet` uses a transparent background, light gridlines, top legend, no mode bar, 320/240 primary/secondary heights, 56 px KPI sparklines with zero baselines, three-point trend gates, labelled threshold lines, rounded bars and latest-point markers. No pies, donuts or gauges.
- **Filters**: sidebar filters in `helpers/filters.py`; applied to DataFrames after read. Only rendered when the column exists. State is mirrored to `st.query_params`; Reset filters clears page-prefixed keys.
- **Page scaffold**: shared header with live-state pill, data-as-of and cache chips, IST tooltip, stale alert, controls, responsive KPI grid, section cards, primary chart(s), detail table and "How to read this". Empty and error states are distinct and include safe reason codes.
- **Time**: compute in UTC, display in IST (`Asia/Kolkata`) via `helpers/format.py`.

## Live indicator

| State | Condition |
|---|---|
| `REPLAY` | `DASHBOARD_DEMO` is set; always wins, so demo never claims LIVE |
| `OFFLINE` | read failed; no new data is shown |
| `PAUSED` | auto-refresh is paused; the data is not advancing |
| `STALE` | no newest timestamp, no threshold, or newest data is past the threshold |
| `LIVE` | newest data is within the configured freshness threshold |

The header shows `Data as of <newest batch>`, `Page refreshed just now` and `Next refresh in Y s` from the actual `read_at` cache timestamp. **Refresh now** clears the cache and works while paused. Realtime pages use `st.fragment(run_every=...)` only for real, unpaused data; demo and paused pages do not auto-refresh. Change highlights use prior values in session state, and failure toasts are deduplicated by message. No decorative timers or fake motion are used.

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
├── domain/                 # status, live state, Overview metrics, trust-score logic
├── helpers/                # theme, style, components, live cadence, layout, filters, charts
├── pages/control/          # overview, batch_state, watermark_lag, watermark_history
├── pages/audit/            # dbt_tests, failing_tests, reconciliation, task_durations, errors
├── pages/realtime/         # stream_health, throughput, event_quality, detention_alerts
├── pages/ask/              # Ask the pipeline standalone page
├── ask/                    # SQL guard, schema context, model client, runner, charts, recorded SQL
├── fixtures/               # per-view CSV snapshots for demo mode
├── tests/                  # registry, guard, filters, charts, components, theme, live, trust, smoke, ask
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

## Ask the pipeline

The **Ask** section adds one standalone page. A user question is treated as untrusted input. An LLM receives only the question and generated schema context for the allowlisted views; result rows are never sent back to the model. Its reply must be exactly one `SELECT` or `UNANSWERABLE`. `ask/sql_guard.py` rejects unknown views/columns, `SELECT *`, comments, extra statements, non-read-only SQL, disallowed functions, subquery sources, table functions, and system catalogs; it injects or caps `LIMIT`. Queries are re-validated immediately before execution.

**Views only.** Phase 1 can query only the 12 views in `contracts/views.yml`. It cannot query `bronze`, `silver`, `gold`, `marts`, PII, source systems, `pg_*`, `information_schema`, or any new table. Ask adds no views, grants, SQL migrations, warehouse access, or write path. Live reads reuse the shared `dashboard_ro` read-only engine in a read-only transaction with a statement timeout. A standalone-page exception to the usual single-`VIEW` contract is recorded in `app.py`; ordinary pages are unchanged.

Answers include a deterministic caption, result table, chart only when shape fits, collapsed **Show SQL**, guard badge, reason-coded safe errors, truncation state, and read time. Charts are bar for category + numeric, line for time + numeric, or table only. Timestamps display in IST; processing and query results remain UTC. Session caps, `Retry-After`, recorded suggestions, and safe replay labeling are applied.

- **Demo:** `DASHBOARD_DEMO=1 make dashboard`. Every allowlisted CSV fixture is loaded into in-memory DuckDB under its schema-qualified view name; output is labeled **Replay of recorded data, not live**. No LLM secrets are needed for the three recorded suggestion chips.
- **Secrets:** add placeholder `[llm]` values in `.streamlit/secrets.toml.example`; real `.streamlit/secrets.toml` stays gitignored. `base_url`, `api_key`, `model`, and optional `fallback_models` come from `st.secrets["llm"]`; no model name is hardcoded. Use a separate API key and read-only `dashboard_ro`, never pipeline write credentials.
- **Suggestions:** recorded SQL runs through the same guard and runner without an LLM.
- **Golden:** `make ask-eval` runs optional live-model checks over golden questions; it is not part of CI. `ASK_EVAL_ARGS="--max-calls 5"` sets the provider-call budget (default 20, retries and fallback models included), the run stops at the first 429 instead of retrying, and a failed check prints the model SQL plus expected versus actual columns. Offline CI runs recorded golden SQL against fixtures.
- **Tuning:** `ASK_MAX_ROWS` (default 200), `ASK_STATEMENT_TIMEOUT_SECONDS` (default 10), `ASK_QUESTION_CAP` (default 10).

## Refresh

| Data | Cache TTL | Mechanism |
|---|---|---|
| Control/Audit views | 60 s | `st.cache_data` TTL plus header **Refresh now** |
| Realtime views | 10 s | `st.cache_data` TTL from contract; all realtime pages auto-refresh via `st.fragment(run_every="10s")` only when data is real and unpaused |
| Demo or paused pages | none | No auto-refresh; replay stays still and the header explains why |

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
| `make ask-eval` | Optional live-model golden questions with `ASK_EVAL_ARGS` call cap; not run in CI |
