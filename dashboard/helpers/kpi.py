"""KPI card helpers."""

from __future__ import annotations

from dashboard.helpers.components import kpi_card as _card


def kpi(
    label: str, value: str | float, *, hint: str | None = None, delta: str | None = None
) -> None:
    _card(label, str(value), help_text=hint or "", delta=delta or "")


def card(
    label: str, value: str, *, status: str = "unknown", hint: str | None = None
) -> None:
    _card(label, value, status=status, help_text=hint or "")
