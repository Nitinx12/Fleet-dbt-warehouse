"""Dashboard tuning: page metadata, cache TTLs, thresholds, demo flag."""

from __future__ import annotations

import os
from zoneinfo import ZoneInfo

PAGE_TITLE = "Fleet Warehouse Dashboard"
LAYOUT = "wide"

DISPLAY_TZ = ZoneInfo("Asia/Kolkata")
DISPLAY_TZ_LABEL = "IST"

CACHE_TTL_SECONDS = 60
REALTIME_CACHE_SECONDS = 10
REALTIME_FRAGMENT_SECONDS = 10

BATCH_STALE_AFTER_SECONDS = 26 * 3600
SLA_SCHEDULE_HOUR_IST = 2
SLA_SCHEDULE_MINUTE_IST = 0

WATERMARK_LAG_WARN_SECONDS = 3600
WATERMARK_LAG_FAIL_SECONDS = 6 * 3600

RECON_TOLERANCE_PCT_DEFAULT = 0.0
STREAM_LAG_WARN_SECONDS = 300
STREAM_LAG_FAIL_SECONDS = 900
STREAM_FRESHNESS_WARN_SECONDS = 300
STREAM_FRESHNESS_FAIL_SECONDS = 900

SUCCESS_RATE_WARN_PCT = 85.0
SUCCESS_RATE_OK_PCT = 95.0
DQ_PASS_RATE_WARN_PCT = 95.0
DQ_PASS_RATE_OK_PCT = 99.0

# Mart trust score weights (sum 100). Missing input => component N/A, never green.
TRUST_WEIGHT_FRESHNESS = 40
TRUST_WEIGHT_TESTS = 35
TRUST_WEIGHT_RECONCILIATION = 25
TRUST_WARN_SCORE = 75
TRUST_FAIL_SCORE = 60


def demo_enabled() -> bool:
    """True when DASHBOARD_DEMO selects bundled fixture snapshots."""
    return os.environ.get("DASHBOARD_DEMO", "").strip().lower() in {"1", "true", "yes"}
