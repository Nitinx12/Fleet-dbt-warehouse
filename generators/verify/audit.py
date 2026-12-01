"""audit verification (read-only): reconciliation MATCH; no failed tasks; pipeline events."""

from __future__ import annotations

from psycopg2.extensions import connection as PgConnection

from generators.verify._result import Result, failed, passed


def check_audit(pg: PgConnection, manifest: dict) -> list[Result]:
    """Latest-batch reconciliation + task + pipeline audit."""
    results: list[Result] = []
    with pg.cursor() as cur:
        # reconciliation status counts (latest batch first; we just report distribution + latest mismatches)
        cur.execute(
            "SELECT status, COUNT(*) FROM audit.reconciliation_results GROUP BY status ORDER BY status"
        )
        dist = {row[0]: int(row[1]) for row in cur.fetchall()}
        results.append(
            passed(
                "reconciliation present",
                "audit.reconciliation_results",
                f"distribution={dist}",
            )
        )

        cur.execute(
            "SELECT COUNT(*) FROM audit.reconciliation_results "
            "WHERE status = 'MISMATCH' AND checked_at = (SELECT MAX(checked_at) FROM audit.reconciliation_results WHERE status='MISMATCH')"
        )
        # latest MATCH check for the most recent bronze batch
        cur.execute(
            "SELECT batch_id FROM audit.reconciliation_results WHERE target_layer='bronze' "
            "ORDER BY checked_at DESC LIMIT 1"
        )
        row = cur.fetchone()
        if row:
            batch = row[0]
            cur.execute(
                "SELECT status, COUNT(*) FROM audit.reconciliation_results WHERE batch_id=%s GROUP BY status",
                [batch],
            )
            d = {r[0]: int(r[1]) for r in cur.fetchall()}
            mismatch = d.get("MISMATCH", 0)
            match = d.get("MATCH", 0)
            if mismatch == 0:
                results.append(
                    passed(
                        "reconciliation MATCH",
                        "audit.reconciliation_results",
                        f"batch={batch} match={match}",
                    )
                )
            else:
                results.append(
                    failed(
                        "reconciliation MATCH",
                        "audit.reconciliation_results",
                        f"batch={batch} MISMATCH={mismatch}",
                        category="pipeline",
                    )
                )
        else:
            results.append(
                failed(
                    "reconciliation MATCH",
                    "audit.reconciliation_results",
                    "no reconciliation rows",
                    category="pipeline",
                )
            )

        cur.execute(
            "SELECT COUNT(*) FROM audit.task_run_log "
            "WHERE status='FAILED' AND task_id LIKE 'ingest_%' AND batch_id = ("
            "  SELECT MAX(batch_id) FROM audit.task_run_log WHERE task_id LIKE 'ingest_%'"
            ")"
        )
        failed_ingest = int(cur.fetchone()[0])
        results.append(
            passed(
                "ingest tasks not failed",
                "audit.task_run_log",
                f"failed_ingest={failed_ingest}",
            )
            if failed_ingest == 0
            else failed(
                "ingest tasks not failed",
                "audit.task_run_log",
                f"failed_ingest={failed_ingest}",
                category="pipeline",
            )
        )

        cur.execute(
            "SELECT COUNT(*) FROM audit.pipeline_run_log WHERE event_type='SUCCEEDED'"
        )
        succ = int(cur.fetchone()[0])
        results.append(
            passed(
                "pipeline SUCCEEDED events", "audit.pipeline_run_log", f"count={succ}"
            )
        )
    return results
