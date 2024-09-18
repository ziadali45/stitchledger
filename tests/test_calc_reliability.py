"""Exact outcomes for reliability calculators."""

from __future__ import annotations

import pytest
from tests.conftest import assert_calc_case, assert_calc_refusal

CASES = [
    (
        # Availability 432/480, performance 810/1000, quality 783/810:
        # 0.90 x 0.81 x 0.9667 = 70.47, performance binds.
        "oee-score",
        {
            "planned_minutes": "480",
            "downtime_minutes": "48",
            "ideal_pieces": "1000",
            "actual_pieces": "810",
            "good_pieces": "783",
        },
        {
            "availability_pct": "90.00",
            "performance_pct": "81.00",
            "quality_pct": "96.67",
            "oee_pct": "70.47",
            "binding_loss": "performance",
            "verdict": "improvement_headroom",
        },
    ),
    (
        "oee-score",
        {
            "planned_minutes": "480",
            "downtime_minutes": "0",
            "ideal_pieces": "1000",
            "actual_pieces": "950",
            "good_pieces": "931",
        },
        {
            "availability_pct": "100.00",
            "performance_pct": "95.00",
            "quality_pct": "98.00",
            "oee_pct": "93.10",
            "binding_loss": "performance",
            "verdict": "world_class",
        },
    ),
    (
        "oee-score",
        {
            "planned_minutes": "480",
            "downtime_minutes": "480",
            "ideal_pieces": "1000",
            "actual_pieces": "0",
            "good_pieces": "0",
        },
        {"oee_pct": "0.00", "binding_loss": "availability"},
    ),
    (
        # 2.5h x 120 pieces x 85c contribution = 25,500c lost, plus repair.
        "downtime-cost",
        {
            "downtime_hours": "2.5",
            "bottleneck_pieces_per_hour": "120",
            "contribution_cents_per_piece": "85",
            "repair_cost_cents": "5000",
        },
        {
            "lost_pieces": "300",
            "lost_contribution_cents": "25500",
            "total_downtime_cost_cents": "30500",
            "cost_per_hour_cents": "12200",
            "verdict": "contribution_dominates",
        },
    ),
    (
        "downtime-cost",
        {
            "downtime_hours": "1",
            "bottleneck_pieces_per_hour": "10",
            "contribution_cents_per_piece": "50",
            "repair_cost_cents": "10000",
        },
        {
            "lost_contribution_cents": "500",
            "total_downtime_cost_cents": "10500",
            "verdict": "repair_dominates",
        },
    ),
    (
        # Lead-time use 12.5 x 1.6 = 20, plus 5 safety; max adds one month.
        "spare-parts-stock",
        {
            "usage_per_month": "12.5",
            "lead_time_months": "1.6",
            "safety_stock": "5",
            "unit_cost_cents": "250",
        },
        {
            "reorder_point_units": 25,
            "max_stock_units": 38,
            "stock_value_cents": 9500,
            "months_of_cover_at_max": "3.00",
            "verdict": "buffered_bin",
        },
    ),
    (
        "spare-parts-stock",
        {"usage_per_month": "4", "lead_time_months": "0.5", "unit_cost_cents": "100"},
        {
            "reorder_point_units": 2,
            "max_stock_units": 6,
            "stock_value_cents": 600,
            "months_of_cover_at_max": "1.50",
            "verdict": "lean_bin",
        },
    ),
    (
        "maintenance-backlog-weeks",
        {"backlog_hours": "120", "crew_hours_per_week": "40", "target_weeks": "2"},
        {
            "backlog_weeks": "3.00",
            "required_crew_hours_per_week": "60.00",
            "extra_crew_hours_per_week": "20.00",
            "verdict": "backlog_exceeds_target",
        },
    ),
    (
        "maintenance-backlog-weeks",
        {"backlog_hours": "30"},
        {
            "backlog_weeks": "0.75",
            "required_crew_hours_per_week": "15.00",
            "extra_crew_hours_per_week": "0.00",
            "verdict": "backlog_controlled",
        },
    ),
    (
        # Saving 40h x 5,000c + 100,000c repair = 300,000c a year.
        "replacement-payback",
        {
            "new_machine_cost_cents": "1200000",
            "annual_downtime_hours": "40",
            "downtime_cost_cents_per_hour": "5000",
            "annual_repair_cents": "100000",
        },
        {
            "annual_saving_cents": "300000",
            "payback_years": "4.00",
            "five_year_net_cents": "300000",
            "verdict": "keep_repairing",
        },
    ),
    (
        "replacement-payback",
        {
            "new_machine_cost_cents": "600000",
            "annual_downtime_hours": "40",
            "downtime_cost_cents_per_hour": "5000",
            "annual_repair_cents": "100000",
        },
        {"payback_years": "2.00", "five_year_net_cents": "900000", "verdict": "replace"},
    ),
    (
        "criticality-score",
        {"breakdowns_per_year": "12", "downtime_hours_per_breakdown": "10", "line_stop_bp": "7500"},
        {
            "gross_downtime_hours": "120.00",
            "expected_line_stop_hours": "90.00",
            "band": "major",
            "verdict": "major",
        },
    ),
    (
        "criticality-score",
        {"breakdowns_per_year": "20", "downtime_hours_per_breakdown": "8"},
        {"expected_line_stop_hours": "160.00", "band": "critical"},
    ),
    (
        "criticality-score",
        {"breakdowns_per_year": "4", "downtime_hours_per_breakdown": "5", "line_stop_bp": "5000"},
        {"gross_downtime_hours": "20.00", "expected_line_stop_hours": "10.00", "band": "minor"},
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_reliability_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    assert_calc_case(name, params, expected, "production")


REFUSALS = [
    (
        "oee-score",
        {
            "planned_minutes": "480",
            "downtime_minutes": "481",
            "ideal_pieces": "1000",
            "actual_pieces": "10",
            "good_pieces": "10",
        },
        "bad_downtime",
    ),
    (
        "oee-score",
        {
            "planned_minutes": "480",
            "downtime_minutes": "0",
            "ideal_pieces": "1000",
            "actual_pieces": "10",
            "good_pieces": "11",
        },
        "bad_counts",
    ),
    (
        "downtime-cost",
        {
            "downtime_hours": "0",
            "bottleneck_pieces_per_hour": "120",
            "contribution_cents_per_piece": "85",
        },
        "out_of_range",
    ),
    (
        "replacement-payback",
        {
            "new_machine_cost_cents": "600000",
            "annual_downtime_hours": "0",
            "downtime_cost_cents_per_hour": "5000",
        },
        "no_saving",
    ),
]


@pytest.mark.parametrize(("name", "params", "code"), REFUSALS)
def test_reliability_calculator_refusals(name: str, params: dict[str, str], code: str) -> None:
    assert_calc_refusal(name, params, code)
