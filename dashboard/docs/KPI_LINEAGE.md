# KPI lineage

| Page | KPI | Source | Formula / null rule | Threshold / independent check |
|---|---|---|---|---|
| Overview | Latest batch | `audit.v_batch_summary` | Status of newest `finished_at`/`started_at` row; N/A without a dated row. | Batch status; pandas sort. |
| Overview | Success rate | `audit.v_batch_summary` | succeeded / (succeeded + failed + cancelled) for terminal runs of the selected DAG; N/A with no terminal rows. | `SUCCESS_RATE_OK_PCT`, `SUCCESS_RATE_WARN_PCT`; pandas status counts. |
| Overview | Failed batches | `audit.v_batch_summary` | Count `status = FAILED` in the selected window and DAG. | Zero OK; pandas count. |
| Overview | DQ pass rate | `audit.v_batch_summary` | `1 - sum(dq_checks_failed) / sum(dq_checks_total)` where total is positive; N/A at zero. | `DQ_PASS_RATE_OK_PCT`, `DQ_PASS_RATE_WARN_PCT`; pandas sums. |
| Overview | Recon mismatches | `audit.v_reconciliation_latest` | Count rows with `status = MISMATCH` after that view has selected the latest check per target; N/A when the read fails. | Zero OK; pandas status count. |
| Overview | Trust score | batch/DQ/reconciliation inputs | Existing configured freshness, tests and reconciliation weighted score; N/A/partial when inputs are missing. | Trust score config; component-score tests. |
| Overview / Stream health | Processing freshness | stream health views | `clock.now() - observed_at`; N/A without observation. | Stream freshness thresholds; timestamp subtraction. |
| Control / Watermark lag | Watermark lag | `control.v_watermark_lag` | `clock.now() - watermark_updated_at`; N/A without timestamp. | Watermark thresholds; timestamp subtraction. |
| Realtime / Open alerts | Open alert age | `realtime.v_alerts_open` | `clock.now() - opened_at` for `OPEN`; N/A otherwise. | Age ordering; timestamp subtraction. |
