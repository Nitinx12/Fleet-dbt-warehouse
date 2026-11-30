"""Overview reconciliation headline is latest-target, not per-batch evidence."""

import pandas as pd

from dashboard.pages.control.overview import reconciliation_mismatches


def test_recon_kpi_counts_latest_targets_not_batch_sum() -> None:
    frame = pd.DataFrame(
        {
            "airflow_dag_id": ["fleet_daily_load"] * 3,
            "status": ["MATCH", "MISMATCH", "MISMATCH"],
        }
    )
    assert reconciliation_mismatches(frame, "fleet_daily_load") == 2
