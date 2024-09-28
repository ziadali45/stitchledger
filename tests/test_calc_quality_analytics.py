"""Exact outcomes for quality-analytics calculators."""

from __future__ import annotations

import pytest
from tests.conftest import assert_calc_case, assert_calc_refusal

CASES = [
    (
        # Lambda 0.2: sigma_ewma = 10 x sqrt(0.2/1.8) = 3.3333,
        # half-width 10, limits 40 to 60 around mean 50.
        "ewma-control-limit",
        {"mean": "50", "sigma": "10", "lambda_bp": "2000"},
        {
            "sigma_ewma": "3.3333",
            "half_width": "10.00",
            "upper_control_limit": "60.00",
            "lower_control_limit": "40.00",
            "verdict": "sensitive_chart",
        },
    ),
    (
        "ewma-control-limit",
        {"mean": "50", "sigma": "10", "lambda_bp": "3000"},
        {
            "sigma_ewma": "4.2008",
            "upper_control_limit": "62.60",
            "lower_control_limit": "37.40",
            "verdict": "balanced_chart",
        },
    ),
    (
        "ewma-control-limit",
        {"mean": "50", "sigma": "10", "lambda_bp": "10000"},
        {
            "sigma_ewma": "10.0000",
            "upper_control_limit": "80.00",
            "lower_control_limit": "20.00",
            "verdict": "responsive_chart",
        },
    ),
    (
        # Subgroup 5 constants A2 0.577, D3 0, D4 2.114; mean range 10.
        "xbar-r-limits",
        {"subgroup_size": "5", "grand_mean": "50", "mean_range": "10"},
        {
            "a2": "0.577",
            "d3": "0",
            "d4": "2.114",
            "xbar_upper_limit": "55.77",
            "xbar_lower_limit": "44.23",
            "r_upper_limit": "21.14",
            "r_lower_limit": "0.00",
            "verdict": "limits_stated",
        },
    ),
    (
        "xbar-r-limits",
        {"subgroup_size": "7", "grand_mean": "100", "mean_range": "20"},
        {
            "a2": "0.419",
            "xbar_upper_limit": "108.38",
            "xbar_lower_limit": "91.62",
            "r_upper_limit": "38.48",
            "r_lower_limit": "1.52",
        },
    ),
    (
        "xbar-r-limits",
        {"subgroup_size": "2", "grand_mean": "50", "mean_range": "10"},
        {"xbar_upper_limit": "68.80", "xbar_lower_limit": "31.20", "r_upper_limit": "32.67"},
    ),
    (
        # Poisson lambda 8, accept 7: acceptance 45.30%. Unsampled
        # 920 pieces at 10% defects escape 41.67 in expectation.
        "defect-escape-probability",
        {"lot_size": "1000", "sample_size": "80", "defect_bp": "1000", "accept_no": "7"},
        {
            "lambda": "8.0000",
            "acceptance_probability_pct": "45.30",
            "unsampled_pieces": 920,
            "expected_defects_in_lot": "100.00",
            "expected_escaped_defects": "41.67",
            "verdict": "high_escape_risk",
        },
    ),
    (
        "defect-escape-probability",
        {"lot_size": "1000", "sample_size": "80", "defect_bp": "250", "accept_no": "7"},
        {
            "lambda": "2.0000",
            "acceptance_probability_pct": "99.89",
            "expected_escaped_defects": "22.97",
            "verdict": "high_escape_risk",
        },
    ),
    (
        "defect-escape-probability",
        {"lot_size": "500", "sample_size": "50", "defect_bp": "100", "accept_no": "5"},
        {
            "lambda": "0.5000",
            "acceptance_probability_pct": "100.00",
            "expected_escaped_defects": "4.50",
            "verdict": "escape_expected",
        },
    ),
    (
        "defect-escape-probability",
        {"lot_size": "100", "sample_size": "80", "defect_bp": "100", "accept_no": "2"},
        {
            "acceptance_probability_pct": "95.26",
            "expected_escaped_defects": "0.19",
            "verdict": "contained",
        },
    ),
    (
        # Work 600 x 12 = 7,200 minutes; effective 384 per operator
        # day, so two operators clear 64 pieces a day in 9.38 days
        # and a five-day target needs four operators.
        "rework-capacity-plan",
        {"open_pieces": "600", "minutes_per_piece": "12", "operators": "2", "target_days": "5"},
        {
            "work_minutes": "7200",
            "effective_minutes_per_operator_day": "384",
            "capacity_pieces_per_day": "64.00",
            "days_to_clear": "9.38",
            "operators_required_for_target": 4,
            "verdict": "capacity_short",
        },
    ),
    (
        "rework-capacity-plan",
        {"open_pieces": "600", "minutes_per_piece": "12", "operators": "4", "target_days": "5"},
        {
            "capacity_pieces_per_day": "128.00",
            "days_to_clear": "4.69",
            "operators_required_for_target": 4,
            "verdict": "capacity_ok",
        },
    ),
    (
        # 20 lots x 80 sampled x 0.5 minutes = 800 inspection
        # minutes; effective 384 per inspector requires three.
        "inspection-staffing",
        {
            "lots_per_day": "20",
            "sample_size": "80",
            "minutes_per_piece": "0.5",
            "available_inspectors": "2",
        },
        {
            "pieces_per_day": 1600,
            "inspection_minutes_per_day": "800",
            "effective_minutes_per_inspector": "384",
            "inspectors_required": 3,
            "minutes_per_available_inspector": "400",
            "verdict": "staffing_short",
        },
    ),
    (
        "inspection-staffing",
        {
            "lots_per_day": "20",
            "sample_size": "80",
            "minutes_per_piece": "0.5",
            "available_inspectors": "3",
        },
        {"inspectors_required": 3, "minutes_per_available_inspector": "267", "verdict": "staffed"},
    ),
    (
        "inspection-staffing",
        {
            "lots_per_day": "0",
            "sample_size": "80",
            "minutes_per_piece": "0.5",
            "available_inspectors": "0",
        },
        {
            "pieces_per_day": 0,
            "inspectors_required": 0,
            "minutes_per_available_inspector": None,
            "verdict": "staffed",
        },
    ),
    (
        # Failure 700,000 of 1,000,000 total quality cost; total is
        # 5% of 20,000,000 revenue.
        "quality-cost-ratio",
        {
            "prevention_cents": "100000",
            "appraisal_cents": "200000",
            "internal_failure_cents": "400000",
            "external_failure_cents": "300000",
            "revenue_cents": "20000000",
        },
        {
            "conformance_cents": 300000,
            "failure_cents": 700000,
            "total_quality_cost_cents": 1000000,
            "failure_share_pct": "70.00",
            "prevention_share_pct": "10.00",
            "appraisal_share_pct": "20.00",
            "total_pct_of_revenue": "5.00",
            "verdict": "failure_dominated",
        },
    ),
    (
        "quality-cost-ratio",
        {
            "prevention_cents": "300000",
            "appraisal_cents": "300000",
            "internal_failure_cents": "200000",
            "external_failure_cents": "200000",
            "revenue_cents": "20000000",
        },
        {
            "failure_share_pct": "40.00",
            "prevention_share_pct": "30.00",
            "verdict": "balanced_quality_spend",
        },
    ),
    (
        "quality-cost-ratio",
        {
            "prevention_cents": "50000",
            "appraisal_cents": "450000",
            "internal_failure_cents": "250000",
            "external_failure_cents": "250000",
            "revenue_cents": "20000000",
        },
        {
            "failure_share_pct": "50.00",
            "prevention_share_pct": "5.00",
            "verdict": "prevention_light",
        },
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_quality_analytics_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    assert_calc_case(name, params, expected, "quality")


REFUSALS = [
    ("ewma-control-limit", {"mean": "50", "sigma": "10", "lambda_bp": "0"}, "bad_lambda"),
    (
        "xbar-r-limits",
        {"subgroup_size": "11", "grand_mean": "50", "mean_range": "10"},
        "unsupported_subgroup",
    ),
    (
        "defect-escape-probability",
        {"lot_size": "100", "sample_size": "101", "defect_bp": "100", "accept_no": "2"},
        "bad_sample",
    ),
    (
        "defect-escape-probability",
        {"lot_size": "1000", "sample_size": "80", "defect_bp": "100", "accept_no": "80"},
        "bad_accept",
    ),
    (
        "rework-capacity-plan",
        {
            "open_pieces": "600",
            "minutes_per_piece": "12",
            "operators": "2",
            "efficiency_bp": "0",
            "target_days": "5",
        },
        "bad_efficiency",
    ),
    (
        "inspection-staffing",
        {
            "lots_per_day": "20",
            "sample_size": "80",
            "minutes_per_piece": "0.5",
            "utilisation_bp": "0",
            "available_inspectors": "2",
        },
        "bad_utilisation",
    ),
    (
        "quality-cost-ratio",
        {
            "prevention_cents": "0",
            "appraisal_cents": "0",
            "internal_failure_cents": "0",
            "external_failure_cents": "0",
            "revenue_cents": "20000000",
        },
        "no_quality_cost",
    ),
]


@pytest.mark.parametrize(("name", "params", "code"), REFUSALS)
def test_quality_analytics_calculator_refusals(
    name: str, params: dict[str, str], code: str
) -> None:
    assert_calc_refusal(name, params, code)
