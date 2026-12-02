"""Shared verify result model + table registry (read-only)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Status = Literal["PASS", "FAIL", "FINDING"]
Category = Literal["generator", "pipeline", "info"]

# table -> (bronze_table, silver_table, key_col, mode)
TABLES: dict[str, tuple[str, str, str, str]] = {
    "customers": ("mysql__customers", "customers", "customer_id", "full_replace"),
    "drivers": ("mysql__drivers", "drivers", "driver_id", "full_replace"),
    "trucks": ("mysql__trucks", "trucks", "truck_id", "full_replace"),
    "trailers": ("mysql__trailers", "trailers", "trailer_id", "full_replace"),
    "routes": ("mysql__routes", "routes", "route_id", "full_replace"),
    "facilities": ("mysql__facilities", "facilities", "facility_id", "full_replace"),
    "loads": ("mysql__loads", "loads", "load_id", "incremental"),
    "trips": ("mysql__trips", "trips", "trip_id", "incremental"),
    "fuel_purchases": (
        "mysql__fuel_purchases",
        "fuel_purchases",
        "fuel_purchase_id",
        "incremental",
    ),
    "delivery_events": (
        "mongo__delivery_events",
        "delivery_events",
        "event_id",
        "incremental",
    ),
    "maintenance_records": (
        "mongo__maintenance_records",
        "maintenance_records",
        "maintenance_id",
        "full_replace",
    ),
    "safety_incidents": (
        "mongo__safety_incidents",
        "safety_incidents",
        "incident_id",
        "full_replace",
    ),
}

DIMS = (
    "dim_customers",
    "dim_drivers",
    "dim_equipment",
    "dim_facilities",
    "dim_routes",
    "dim_date",
)
FACTS = ("fct_delivery_events", "fct_fleet_events", "fct_shipments")


@dataclass
class Result:
    """One check outcome."""

    check: str
    status: Status
    table: str
    keys: list[dict[str, Any]] = field(default_factory=list)
    message: str = ""
    category: Category = "info"

    def __post_init__(self) -> None:
        """Normalise keys to a list of key-dicts."""
        if isinstance(self.keys, dict):
            self.keys = [self.keys]
        elif self.keys is None:
            self.keys = []

    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable."""
        return {
            "check": self.check,
            "status": self.status,
            "table": self.table,
            "keys": self.keys,
            "message": self.message,
            "category": self.category,
        }

    def render(self) -> str:
        """One line for CLI."""
        keys = "" if not self.keys else f" keys={self.keys[:5]}"
        cat = "" if self.category == "info" else f" [{self.category}]"
        return f"{self.status}{cat} {self.check} {self.table}{keys} {self.message}".rstrip()


def passed(
    check: str,
    table: str,
    message: str = "",
    keys: list | None = None,
    category: Category = "info",
) -> Result:
    """PASS result."""
    return Result(
        check=check,
        status="PASS",
        table=table,
        keys=keys or [],
        message=message,
        category=category,
    )


def failed(
    check: str,
    table: str,
    message: str,
    keys: list | None = None,
    category: Category = "generator",
) -> Result:
    """FAIL result (default generator problem)."""
    return Result(
        check=check,
        status="FAIL",
        table=table,
        keys=keys or [],
        message=message,
        category=category,
    )


def finding(check: str, table: str, message: str, keys: list | None = None) -> Result:
    """Pipeline finding (not a generator problem; not a hard FAIL)."""
    return Result(
        check=check,
        status="FINDING",
        table=table,
        keys=keys or [],
        message=message,
        category="pipeline",
    )
