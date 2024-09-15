"""Exact outcomes for people calculators."""

from __future__ import annotations

import pytest
from tests.conftest import refused_call

from stitchledger.engine import run_calc

CASES = [
    (
        "turnover-cost",
        {
            "leavers": "5",
            "hiring_cost_cents": "20000",
            "training_cost_cents": "30000",
            "ramp_weeks": "6",
            "weekly_output_cents": "40000",
        },
        {
            "ramp_loss_cents": "120000",
            "cost_per_leaver_cents": "170000",
            "total_turnover_cost_cents": "850000",
            "verdict": "ramp_dominates",
        },
    ),
    (
        "turnover-cost",
        {
            "leavers": "2",
            "hiring_cost_cents": "50000",
            "training_cost_cents": "50000",
            "ramp_weeks": "4",
            "weekly_output_cents": "10000",
        },
        {"cost_per_leaver_cents": "120000", "verdict": "cash_costs_dominate"},
    ),
    (
        # Hours decay 9000, 8850, ..., 7650: mean 8325bp.
        "fatigue-factor",
        {"shift_hours": "10", "base_efficiency_bp": "9000", "fatigue_bp_per_hour": "150"},
        {
            "final_hour_efficiency_bp": 7650,
            "average_efficiency_bp": "8325",
            "output_loss_pct": "7.50",
            "verdict": "fatigue_material",
        },
    ),
    (
        "fatigue-factor",
        {"shift_hours": "8", "base_efficiency_bp": "9000", "fatigue_bp_per_hour": "50"},
        {"average_efficiency_bp": "8825", "output_loss_pct": "1.94", "verdict": "fatigue_minor"},
    ),
    (
        "piece-rate-guarantee",
        {"pieces": "800", "rate_cents_per_piece": "12", "guaranteed_cents": "12000"},
        {
            "piece_earnings_cents": 9600,
            "top_up_cents": 2400,
            "paid_cents": 12000,
            "pieces_to_clear_guarantee": 1000,
            "verdict": "floor_binds",
        },
    ),
    (
        "piece-rate-guarantee",
        {"pieces": "1500", "rate_cents_per_piece": "12", "guaranteed_cents": "12000"},
        {"top_up_cents": 0, "paid_cents": 18000, "verdict": "rate_clears_floor"},
    ),
    (
        "absenteeism-cost",
        {
            "operators": "100",
            "absence_bp": "800",
            "daily_output_cents": "500000",
            "cover_cost_cents_per_day": "3000",
        },
        {
            "expected_absent_operators": "8.00",
            "lost_output_cents_per_day": "40000",
            "cover_cost_cents_per_day": "24000",
            "net_loss_cents_per_day": "16000",
            "verdict": "cover_pays",
        },
    ),
    (
        "absenteeism-cost",
        {
            "operators": "100",
            "absence_bp": "800",
            "daily_output_cents": "500000",
            "cover_cost_cents_per_day": "9000",
        },
        {"net_loss_cents_per_day": "-32000", "verdict": "absorb_absence"},
    ),
    (
        "cross-training-payback",
        {
            "training_cost_cents": "60000",
            "absence_days_covered": "20",
            "daily_cover_saving_cents": "5000",
        },
        {
            "total_saving_cents": 100000,
            "net_benefit_cents": 40000,
            "break_even_days": 12,
            "payback_multiple": "1.67",
            "verdict": "pays_back",
        },
    ),
    (
        "cross-training-payback",
        {
            "training_cost_cents": "60000",
            "absence_days_covered": "5",
            "daily_cover_saving_cents": "5000",
        },
        {"net_benefit_cents": -35000, "payback_multiple": "0.42", "verdict": "insurance_only"},
    ),
    (
        "skill-coverage-index",
        {"certified_operators": "3", "required_operators": "4", "advanced_operators": "1"},
        {
            "weighted_depth": 4,
            "coverage_index_pct": "100.00",
            "shortfall_operators": 1,
            "verdict": "covered",
        },
    ),
    (
        "skill-coverage-index",
        {"certified_operators": "1", "required_operators": "3", "advanced_operators": "1"},
        {"coverage_index_pct": "66.67", "shortfall_operators": 2, "verdict": "single_point"},
    ),
    (
        "skill-coverage-index",
        {"certified_operators": "2", "required_operators": "4"},
        {"weighted_depth": 2, "coverage_index_pct": "50.00", "verdict": "below_bench"},
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_people_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    result = run_calc(name, params)
    assert result["group"] == "production"
    for key, value in expected.items():
        assert str(result[key]) == str(value), (name, key, result[key])


REFUSALS = [
    ("fatigue-factor", {"shift_hours": "25", "base_efficiency_bp": "9000"}, "out_of_range"),
    (
        "skill-coverage-index",
        {"certified_operators": "2", "required_operators": "4", "advanced_operators": "3"},
        "bad_counts",
    ),
]


@pytest.mark.parametrize(("name", "params", "code"), REFUSALS)
def test_people_calculator_refusals(name: str, params: dict[str, str], code: str) -> None:
    error = refused_call(run_calc, name, params)
    assert error.code == code
    assert error.exit_code == 2
