"""Status badges with semantic tokens and text labels."""

from __future__ import annotations

from dashboard.domain.status import Status
from dashboard.helpers.components import state_pill


def status_badge(status: object, label: str | None = None) -> None:
    """Render a status badge; never rely on color alone."""
    state_pill(status, label)


def badge(status: Status, label: str | None = None) -> None:
    """Backward-compatible badge."""
    status_badge(status, label=label)
