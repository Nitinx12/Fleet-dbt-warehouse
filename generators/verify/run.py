"""verify CLI (read-only): python -m generators.verify.run [--manifest <path>]."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from generators.config import guards
from generators.config.settings import SettingsError, load_settings
from generators.connections import pg as pg_conn
from generators.manifest.writer import latest_manifest, load_manifest
from generators.verify import audit, bronze, control, gold, report, silver


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="generators.verify.run", description=__doc__)
    parser.add_argument(
        "--manifest",
        default=None,
        help="manifest path; default latest in out/manifests",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run read-only verification; non-zero on any FAIL. Writes only its own report."""
    args = _arguments(argv)
    try:
        settings = load_settings()
    except SettingsError as e:
        print(f"FAIL settings: {e}", file=sys.stderr)
        return 2

    # resolve manifest
    manifest_path = Path(args.manifest) if args.manifest else latest_manifest()
    if manifest_path is None or not manifest_path.is_file():
        print(
            "FAIL: no manifest found; pass --manifest or run generators.gen first",
            file=sys.stderr,
        )
        return 1
    manifest = load_manifest(manifest_path)
    print(f"manifest: {manifest_path}")

    # read-only Postgres; host allow-listed; never writes
    try:
        pg = pg_conn.connect_readonly(settings)
    except guards.GuardError as e:
        print(f"FAIL guard: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"FAIL connect: {type(e).__name__}: {e}", file=sys.stderr)
        return 1

    results = []
    try:
        results += bronze.check_bronze(pg, manifest)
        results += silver.check_silver(pg, manifest)
        results += gold.check_gold(pg, manifest)
        results += audit.check_audit(pg, manifest)
        results += control.check_control(pg, manifest)
    finally:
        pg.close()

    print(report.render(results))
    summary = report.summarize(results)
    print(
        f"== summary: passed={summary['passed']} failed={summary['failed']} findings={summary['findings']}"
    )
    print(
        f"generator problems: {len(summary['generator_problems'])}; pipeline findings: {len(summary['pipeline_findings'])}"
    )
    out = report.write_report(results, manifest_path=str(manifest_path))
    print(f"report: {out}")
    return 1 if report.any_fail(results) else 0


if __name__ == "__main__":
    sys.exit(main())
