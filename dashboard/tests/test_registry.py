"""Contract registry: allowlist loading and rejection."""

import pytest

from dashboard.data import registry


def test_batch_current_is_allowlisted() -> None:
    spec = registry.spec_for("control.v_batch_current")
    assert spec.ttl_seconds == 60
    assert spec.columns["status"] == "text"
    assert "started_at" in spec.columns


def test_unknown_view_rejected() -> None:
    with pytest.raises(registry.UnknownViewError):
        registry.spec_for("bronze.trucks")


def test_every_view_has_columns_and_ttl() -> None:
    for spec in registry.load_views().values():
        assert spec.columns
        assert spec.ttl_seconds > 0
        assert set(spec.columns.values()) <= registry.KNOWN_TYPES
