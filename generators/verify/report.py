"""Verify report: two categories separated; JSON output; non-zero on FAIL."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from generators.verify._result import Result

REPORT_DIR = Path(__file__).resolve().parents[1] / "out" / "reports"


def render(results: list[Result]) -> str:
    """Human-readable lines."""
    return "\n".join(r.render() for r in results)


def summarize(results: list[Result]) -> dict:
    """Counts by status + separated categories."""
    gen = [r for r in results if r.category == "generator"]
    pipe = [r for r in results if r.category == "pipeline"]
    return {
        "passed": sum(1 for r in results if r.status == "PASS"),
        "failed": sum(1 for r in results if r.status == "FAIL"),
        "findings": sum(1 for r in results if r.status == "FINDING"),
        "generator_problems": [r.to_dict() for r in gen if r.status == "FAIL"],
        "pipeline_findings": [r.to_dict() for r in pipe],
    }


def any_fail(results: list[Result]) -> bool:
    """True if any hard FAIL."""
    return any(r.status == "FAIL" for r in results)


def write_report(
    results: list[Result], *, manifest_path: str | None, report_dir: Path | None = None
) -> Path:
    """Write JSON report to out/reports (verify never writes anything else)."""
    directory = report_dir or REPORT_DIR
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = directory / f"verify-{stamp}.json"
    payload = {
        "manifest": manifest_path,
        "summary": summarize(results),
        "results": [r.to_dict() for r in results],
    }
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return path
