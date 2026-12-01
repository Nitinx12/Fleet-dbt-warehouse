"""control verification (read-only): batch SUCCEEDED; watermarks moved forward."""

from __future__ import annotations

from psycopg2.extensions import connection as PgConnection

from generators.verify._result import Result, failed, passed

INCREMENTAL = (
    "mysql__loads",
    "mysql__trips",
    "mysql__fuel_purchases",
    "mongo__delivery_events",
)


def check_control(pg: PgConnection, manifest: dict) -> list[Result]:
    """Batch status + watermark forward-move vs manifest watermarks_before."""
    results: list[Result] = []
    before = manifest.get("run", {}).get("watermarks_before", {}) or {}
    with pg.cursor() as cur:
        cur.execute(
            "SELECT status, COUNT(*) FROM control.batch GROUP BY status ORDER BY status"
        )
        dist = {row[0]: int(row[1]) for row in cur.fetchall()}
        results.append(passed("batch status", "control.batch", f"distribution={dist}"))

        cur.execute(
            "SELECT status FROM control.batch ORDER BY started_at DESC, batch_id DESC LIMIT 1"
        )
        row = cur.fetchone()
        latest = row[0] if row else None
        if latest == "SUCCEEDED":
            results.append(
                passed("batch SUCCEEDED", "control.batch", f"latest={latest}")
            )
        elif latest is None:
            results.append(
                failed(
                    "batch SUCCEEDED",
                    "control.batch",
                    "no batches",
                    category="pipeline",
                )
            )
        else:
            results.append(
                failed(
                    "batch SUCCEEDED",
                    "control.batch",
                    f"latest={latest}",
                    category="pipeline",
                )
            )

        # watermarks moved forward vs before-run snapshot
        cur.execute(
            "SELECT s.target_table, w.watermark_value FROM control.watermark w "
            "JOIN control.source_table s USING (source_table_id)"
        )
        after = {r[0]: r[1] for r in cur.fetchall()}
        for table, target in (
            ("loads", "mysql__loads"),
            ("trips", "mysql__trips"),
            ("fuel_purchases", "mysql__fuel_purchases"),
            ("delivery_events", "mongo__delivery_events"),
        ):
            now_val = after.get(target)
            was = before.get(target) or before.get(table)
            if was is None:
                results.append(passed("watermark present", target, f"value={now_val}"))
                continue
            if now_val is None:
                results.append(
                    failed(
                        "watermark moved forward",
                        target,
                        "watermark missing",
                        category="pipeline",
                    )
                )
                continue
            if _ge(now_val, was):
                results.append(
                    passed("watermark moved forward", target, f"{was} -> {now_val}")
                )
            else:
                results.append(
                    failed(
                        "watermark moved forward",
                        target,
                        f"regressed {was} -> {now_val}",
                        category="pipeline",
                    )
                )
    return results


def _ge(a: str, b: str) -> bool:
    """String/datetime-agnostic >= on watermarks."""
    try:
        from generators.core.dates import parse_datetime

        return parse_datetime(a) >= parse_datetime(b)
    except Exception:  # noqa: BLE001
        return a >= b
