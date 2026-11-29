# Dashboard view findings

This inventory is derived from `06_audit_relationships.sql`, `09_dashboard_views.sql`, and `10_dashboard_views.sql`. Dashboard calculations use the contracted timestamp instead of precomputed live-only age columns.

| View | Grain | Time column | Metric definition and page agreement |
|---|---|---|---|
| `control.v_batch_current` | newest batch per pipeline | `finished_at` | `duration_seconds` is elapsed batch seconds; page uses it as a duration. |
| `audit.v_batch_summary` | one row per batch | `started_at` | Task, dbt and DQ counts are per batch. `recon_mismatches` counts mismatched reconciliation records for that batch, not row differences. |
| `audit.v_dbt_results` | one dbt node result | `executed_at` | `execution_seconds` is node execution duration. |
| `audit.v_data_quality_results` | one DQ check result | `checked_at` | `failing_rows` is the failing-row count for one check; `status` is the check outcome. |
| `control.v_watermark_lag` | active incremental source table | `watermark_updated_at` | SQL emits `lag_seconds` with `now()`; dashboard recomputes it from the timestamp. |
| `control.v_watermark_history_recent` | watermark history record | `changed_at` | `change_type` distinguishes advances and resets. |
| `audit.v_reconciliation_latest` | newest reconciliation result per target layer/object | `checked_at` | `difference_pct` is `abs(row_difference) / source_row_count * 100`; status is the source of out-of-tolerance targets. |
| `audit.v_task_durations` | task attempt | `started_at` | `duration_seconds` is task elapsed seconds and is not milliseconds. |
| `audit.v_errors_recent` | redacted error record | `occurred_at` | `BATCH_FAILED` rows are failure evidence, separate from failed batch counts. |
| `audit.v_stream_health_latest` | latest health row per stream | `observed_at` | `newest_event_age_seconds` is event-time lag. Processing freshness is recomputed as clock minus `observed_at`. |
| `audit.v_stream_health_history` | stream health observation | `observed_at` | Counter values are recorded observations; time series are replayed in demo mode. |
| `realtime.v_alerts_open` | detention alert | `opened_at` | SQL `age_minutes` uses `now()` only for open alerts; dashboard recomputes age from `opened_at`. |

No contracted view exposes latitude and longitude, so a geographic map is not supported without inventing data.
