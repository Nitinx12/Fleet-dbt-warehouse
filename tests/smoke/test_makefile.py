"""Validate the Makefile's safe public verification targets."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.create_demo_password import create_demo_password

ROOT = Path(__file__).resolve().parents[2]
MAKEFILE = ROOT / "Makefile"


def _make(*args: str) -> str:
    """Run make for a safe help or dry-run assertion."""
    if shutil.which("make") is None:
        pytest.skip("make is not installed")
    completed = subprocess.run(
        ["make", *args],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    return completed.stdout


def test_help_documents_verify_target() -> None:
    """Expose the verification command in the generated help output."""
    help_output = _make("help")

    assert "verify" in help_output
    assert "Run all non-destructive local quality checks." in help_output


def test_backfill_target_passes_table_and_dates_to_ingestion() -> None:
    """Expose the one-table date window through Make."""
    help_output = _make("help")
    dry_run = _make(
        "--dry-run", "backfill", "TABLE=loads", "FROM=2022-01-01", "TO=2022-01-31"
    )
    assert "Backfill one cursor table" in help_output
    assert (
        'scripts/ingestion.py --table "$BACKFILL_TABLE" --from "$BACKFILL_FROM" --to "$BACKFILL_TO"'
        in dry_run
    )


def test_stream_test_uses_docker_on_windows_without_java() -> None:
    """Keep the complete unit selection on both the Windows fallback and host paths."""
    dry_run = _make("--dry-run", "stream-test", "OS=Windows_NT")
    assert "command -v java" in dry_run
    assert "--target stream-tests" in dry_run
    assert "--network none" in dry_run
    assert dry_run.count("-m pytest kafka/tests/unit -m unit") == 2


def test_local_stack_targets(tmp_path: Path) -> None:
    """Expose the local stack commands and build fixtures on isolated Postgres."""
    help_output = _make("help")
    dry_run = _make("--dry-run", "demo-local", "DEMO_PG_PORT=55433")
    stop = _make("--dry-run", "demo-down")

    for target in ("airflow-test", "airflow-up", "demo-local", "demo-down"):
        assert target in help_output
    assert "docker compose -p fleet-demo-55433" in dry_run
    assert "scripts/create_demo_password.py" in dry_run
    assert "DEMO_PG_PASSWORD_FILE=" in dry_run
    assert dry_run.index("up --detach --wait") < dry_run.index(" demo PG_HOST=")
    assert 'PG_PORT="55433"' in dry_run
    assert "PG_DBNAME=fleet_dev" in dry_run
    assert "load_fixtures.py" in dry_run
    assert "publish-marts" not in dry_run
    assert "docker compose -p fleet-demo-55432" in stop
    assert "stop postgres" in stop

    password_file = tmp_path / "fixture-password"
    create_demo_password(password_file)
    original = password_file.read_text(encoding="ascii")
    create_demo_password(password_file)
    assert len(original) >= 32
    assert original == password_file.read_text(encoding="ascii")


def test_contracts_check_is_a_documented_read_only_target() -> None:
    """Keep the preflight contract check available through Make."""
    help_output = _make("help")
    dry_run = _make("--dry-run", "contracts-check")

    assert "contracts-check" in help_output
    assert "scripts/check_contracts.py" in dry_run
    assert "psql" not in dry_run


def test_verify_dry_run_contains_only_quality_checks() -> None:
    """Keep verification independent of database and dbt write targets."""
    dry_run = _make("--dry-run", "verify")

    assert "ruff check ." in dry_run
    assert "pytest" in dry_run
    assert "scripts/run_dbt.py" not in dry_run
    assert "psql" not in dry_run


def test_help_documents_python_test_targets() -> None:
    """Expose the unit, integration, smoke and full test commands in help."""
    help_output = _make("help")

    for target in ("py-test", "py-unit", "py-integration", "py-smoke"):
        assert target in help_output


def test_py_test_dry_run_runs_the_full_suite() -> None:
    """Keep the default Python test target read-only."""
    dry_run = _make("--dry-run", "py-test")

    assert "pytest" in dry_run
    assert "--cov" not in dry_run
    assert "psql" not in dry_run


def test_notebooks_dry_run_executes_the_runner() -> None:
    """Keep notebook execution behind its own non-mutating target."""
    dry_run = _make("--dry-run", "notebooks")

    assert "scripts/run_notebooks.py" in dry_run
    assert "--inplace" not in dry_run


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PATH fallback")
def test_dotnet_fallback_when_not_on_path() -> None:
    """Resolve the installed .NET SDK even with a stale Windows PATH."""
    if shutil.which("dotnet") is None:
        pytest.skip("dotnet is not installed")
    env = os.environ.copy()
    env["PATH"] = ";".join(
        part
        for part in env.get("PATH", "").split(";")
        if part and "dotnet" not in part.lower()
    )
    completed = subprocess.run(
        ["make", "-s", "--eval", "print-dotnet: ; @echo $(DOTNET)", "print-dotnet"],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert "dotnet.exe" in completed.stdout.lower()


def test_dashboard_test_uses_overlay_python() -> None:
    """Run pytest through the requirements overlay interpreter."""
    dry_run = _make("--dry-run", "dashboard-test")

    assert (
        "--with-requirements requirements.txt python -m pytest dashboard/tests"
        in dry_run
    )


def test_destructive_targets_keep_the_confirmation_guard() -> None:
    """Require an explicit confirmation before destructive operations."""
    makefile = MAKEFILE.read_text(encoding="utf-8")

    for target in (
        "db-init",
        "dbt-full-refresh",
        "distclean",
        "tf-apply",
        "tf-destroy",
    ):
        start = makefile.index(f"{target}:")
        end = makefile.find("\n\n", start)
        body = makefile[start:] if end == -1 else makefile[start:end]
        assert "$(call confirm_destructive)" in body
