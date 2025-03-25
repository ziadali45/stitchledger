"""Freight calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

FREIGHT_CASES = [
    (
        "sea-freight-cbm-cost",
        {"cbm": "28", "rate_per_cbm": "120.00", "cartons": "400"},
        {"total_cents": 336000, "cents_per_carton": "840.00"},
    ),
    (
        "air-freight-premium",
        {"kg": "1000", "air_rate_per_kg": "4.50", "sea_rate_per_kg": "0.60"},
        {"premium_cents": 390000, "multiple": "7.50", "verdict": "premium_steep"},
    ),
    (
        "container-turnaround",
        {"containers": "10", "cycle_days": "45", "trips_per_month": "8"},
        {"required_containers": 12, "verdict": "fleet_short"},
    ),
    (
        "port-storage-cost",
        {"containers": "3", "free_days": "7", "storage_days": "12", "rate_per_day": "40.00"},
        {"chargeable_days": 5, "total_cents": 60000, "verdict": "storage_charged"},
    ),
    (
        "last-mile-cost",
        {"route_km": "120", "cost_per_km": "1.20", "cartons": "60"},
        {"total_cents": 14400, "cents_per_carton": "240.00"},
    ),
    (
        "cross-dock-throughput",
        {"cartons": "960", "dock_doors": "4", "hours": "8"},
        {"cartons_per_door_hour": "30.00", "verdict": "dock_held"},
    ),
]

FREIGHT_REFUSALS = [
    ("sea-freight-cbm-cost", {"cbm": "0", "rate_per_cbm": "120.00", "cartons": "400"}),
    ("cross-dock-throughput", {"cartons": "960", "dock_doors": "0", "hours": "8"}),
]


@calc_cases(FREIGHT_CASES, "planning")
def test_freight_cases() -> None:
    pass


@calc_refusals(FREIGHT_REFUSALS)
def test_freight_refusals() -> None:
    pass
