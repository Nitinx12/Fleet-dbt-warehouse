"""Manifest writer: out/manifests/<run_id>.json; writes even on partial failure."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from generators.manifest.models import Manifest

MANIFEST_DIR = Path(__file__).resolve().parents[1] / "out" / "manifests"


def _now() -> str:
    """UTC ISO timestamp."""
    return datetime.now(UTC).isoformat()


def new_run_id(scenario: str, seed: int) -> str:
    """Sortable run id; no PII."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{scenario}-{seed}"


def write_manifest(manifest: Manifest, *, manifest_dir: Path | None = None) -> Path:
    """Write manifest JSON; atomic-ish; creates dir. Returns path."""
    directory = manifest_dir or MANIFEST_DIR
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{manifest.run.run_id}.json"
    if manifest.run.finished_at is None:
        manifest.run.finished_at = _now()
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(manifest.to_dict(), indent=2, default=str), encoding="utf-8"
    )
    tmp.replace(path)
    return path


def write_manifest_on_failure(
    manifest: Manifest, *, manifest_dir: Path | None = None
) -> Path:
    """Mark failed + write what was actually applied."""
    manifest.run.failed = True
    return write_manifest(manifest, manifest_dir=manifest_dir)


def latest_manifest(manifest_dir: Path | None = None) -> Path | None:
    """Most recent manifest file, or None."""
    directory = manifest_dir or MANIFEST_DIR
    if not directory.is_dir():
        return None
    files = sorted(directory.glob("*.json"), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def load_manifest(path: Path) -> dict:
    """Read a manifest JSON."""
    return json.loads(Path(path).read_text(encoding="utf-8"))
