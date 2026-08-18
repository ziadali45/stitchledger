"""Sourcing calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

SOURCING_CASES = calc_rows(
    "supplier-scorecard-weighted|quality_bp,delivery_bp,cost_bp",
    "9000;8000;7000|weighted_score_pct=82.00;verdict=supplier_strong",
    "supplier-concentration-share|supplier_units,total_units",
    "6000;10000|concentration_pct=60.00;verdict=concentration_high",
    "supplier-switching-payback|switching_cost,saving_per_unit,units",
    "5000.00;0.50;20000|payback_units=10000;net_saving_cents=500000",
    "sourcing-lead-time-cover|lead_days,buffer_days",
    "60;12|cover_pct=20.00;total_days=72",
    "supplier-quality-cost|defect_rate_bp,units,rework_cost",
    "400;10000;2.00|expected_defects=400;quality_cost_cents=80000",
    "supplier-delivery-reliability|on_time,deliveries",
    "45;50|on_time_pct=90.00;late_deliveries=5",
)

SOURCING_REFUSALS = refusal_rows(
    "supplier-concentration-share|supplier_units=12000;total_units=10000",
    "supplier-delivery-reliability|on_time=60;deliveries=50",
)


@calc_cases(SOURCING_CASES, "planning")
def test_sourcing_cases() -> None:
    pass


@calc_refusals(SOURCING_REFUSALS)
def test_sourcing_refusals() -> None:
    pass
