"""Warehouse calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

WAREHOUSE_CASES = [
    (
        "racking-bay-capacity",
        {"bays": "20", "levels": "4", "pallets_per_level": "3"},
        {"pallet_positions": 240, "positions_per_bay": 12},
    ),
    (
        "picking-accuracy-rate",
        {"picks": "10000", "errors": "80"},
        {"accuracy_pct": "99.2000", "errors_per_thousand": "8.00", "verdict": "picking_sloppy"},
    ),
    (
        "putaway-cycle-time",
        {"pallets": "120", "forklifts": "3", "minutes_per_pallet": "6"},
        {"elapsed_minutes": "240.00", "elapsed_hours": "4.00", "verdict": "putaway_held"},
    ),
    (
        "inventory-shrinkage-rate",
        {"book_value": "500000.00", "counted_value": "492500.00"},
        {"shrinkage_cents": 750000, "shrinkage_pct": "1.5000", "verdict": "shrinkage_heavy"},
    ),
    (
        "dock-to-stock-time",
        {"receipt_hours": "8", "putaway_hours": "16", "qc_hours": "24"},
        {"total_hours": "48.00", "total_days": "2.00", "verdict": "dock_held"},
    ),
    (
        "warehouse-labour-productivity",
        {"cartons": "960", "labour_hours": "40", "workers": "5"},
        {"cartons_per_labour_hour": "24.00", "verdict": "productivity_held"},
    ),
]

WAREHOUSE_REFUSALS = [
    ("picking-accuracy-rate", {"picks": "100", "errors": "120"}),
    ("racking-bay-capacity", {"bays": "0", "levels": "4", "pallets_per_level": "3"}),
]


@calc_cases(WAREHOUSE_CASES, "planning")
def test_warehouse_cases() -> None:
    pass


@calc_refusals(WAREHOUSE_REFUSALS)
def test_warehouse_refusals() -> None:
    pass
