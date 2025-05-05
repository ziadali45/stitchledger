"""Sourcing calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

SOURCING_CASES = [
    (
        "supplier-scorecard-weighted",
        {"quality_bp": "9000", "delivery_bp": "8000", "cost_bp": "7000"},
        {"weighted_score_pct": "82.00", "verdict": "supplier_strong"},
    ),
    (
        "supplier-concentration-share",
        {"supplier_units": "6000", "total_units": "10000"},
        {"concentration_pct": "60.00", "verdict": "concentration_high"},
    ),
    (
        "supplier-switching-payback",
        {"switching_cost": "5000.00", "saving_per_unit": "0.50", "units": "20000"},
        {"payback_units": 10000, "net_saving_cents": 500000},
    ),
    (
        "sourcing-lead-time-cover",
        {"lead_days": "60", "buffer_days": "12"},
        {"cover_pct": "20.00", "total_days": 72},
    ),
    (
        "supplier-quality-cost",
        {"defect_rate_bp": "400", "units": "10000", "rework_cost": "2.00"},
        {"expected_defects": 400, "quality_cost_cents": 80000},
    ),
    (
        "supplier-delivery-reliability",
        {"on_time": "45", "deliveries": "50"},
        {"on_time_pct": "90.00", "late_deliveries": 5},
    ),
]

SOURCING_REFUSALS = [
    ("supplier-concentration-share", {"supplier_units": "12000", "total_units": "10000"}),
    ("supplier-delivery-reliability", {"on_time": "60", "deliveries": "50"}),
]


@calc_cases(SOURCING_CASES, "planning")
def test_sourcing_cases() -> None:
    pass


@calc_refusals(SOURCING_REFUSALS)
def test_sourcing_refusals() -> None:
    pass
