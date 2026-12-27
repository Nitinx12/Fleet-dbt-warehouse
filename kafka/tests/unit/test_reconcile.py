"""Test stream reconciliation orchestration."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import Any

import pytest
from fleet_stream.monitor import reconcile as reconcile_module
from fleet_stream.settings import from_env

pytestmark = pytest.mark.unit


def test_reconcile_skips_with_audit_note_when_no_stream_is_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A disabled speed layer is reported without failing the daily batch."""
    calls: list[dict[str, Any]] = []
    monkeypatch.setitem(
        sys.modules,
        "utils.audit",
        SimpleNamespace(log_error=lambda **kwargs: calls.append(kwargs)),
    )
    monkeypatch.setattr(reconcile_module, "fetchone", lambda *_: None)
    assert reconcile_module.reconcile(42, from_env(), airflow_run_id="run-42") == 0
    assert calls[0]["batch_id"] == 42
    assert calls[0]["error_code"] == "STREAM_SKIPPED"
    assert "run-42" in calls[0]["error_message"]


def test_reconcile_passes_batch_and_cutoff_age(monkeypatch: pytest.MonkeyPatch) -> None:
    """The scheduled entry point uses the existing age configuration."""
    calls: list[tuple[int, int]] = []

    def record(batch_id: int, age_hours: int) -> int:
        calls.append((batch_id, age_hours))
        return 1

    monkeypatch.setitem(
        sys.modules,
        "utils.audit",
        SimpleNamespace(
            log_error=lambda **_: pytest.fail(
                "enabled reconciliation must not log a skip"
            )
        ),
    )
    monkeypatch.setattr(reconcile_module, "fetchone", lambda *_: ("ENABLED",))
    monkeypatch.setattr(reconcile_module, "record_comparison", record)
    monkeypatch.setenv("STREAM_MIN_WINDOW_AGE_HOURS", "24")
    assert reconcile_module.reconcile(42, from_env()) == 1
    assert calls == [(42, 24)]
