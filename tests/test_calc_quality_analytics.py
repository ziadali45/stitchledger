"""Exact outcomes for quality-analytics calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

QUALITY_ANALYTICS_CASES = (
    calc_table(
        "ewma-control-limit",
        ("mean", "sigma", "lambda_bp"),
        [
            (
                ("50", "10", "2000"),
                {
                    "sigma_ewma": "3.3333",
                    "half_width": "10.00",
                    "upper_control_limit": "60.00",
                    "lower_control_limit": "40.00",
                    "verdict": "sensitive_chart",
                },
            ),
            (
                ("50", "10", "3000"),
                {
                    "sigma_ewma": "4.2008",
                    "upper_control_limit": "62.60",
                    "lower_control_limit": "37.40",
                    "verdict": "balanced_chart",
                },
            ),
            (
                ("50", "10", "10000"),
                {
                    "sigma_ewma": "10.0000",
                    "upper_control_limit": "80.00",
                    "lower_control_limit": "20.00",
                    "verdict": "responsive_chart",
                },
            ),
        ],
    )
    + calc_table(
        "xbar-r-limits",
        ("subgroup_size", "grand_mean", "mean_range"),
        [
            (
                ("5", "50", "10"),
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
                ("7", "100", "20"),
                {
                    "a2": "0.419",
                    "xbar_upper_limit": "108.38",
                    "xbar_lower_limit": "91.62",
                    "r_upper_limit": "38.48",
                    "r_lower_limit": "1.52",
                },
            ),
            (
                ("2", "50", "10"),
                {
                    "xbar_upper_limit": "68.80",
                    "xbar_lower_limit": "31.20",
                    "r_upper_limit": "32.67",
                },
            ),
        ],
    )
    + calc_table(
        "defect-escape-probability",
        ("lot_size", "sample_size", "defect_bp", "accept_no"),
        [
            (
                ("1000", "80", "1000", "7"),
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
                ("1000", "80", "250", "7"),
                {
                    "lambda": "2.0000",
                    "acceptance_probability_pct": "99.89",
                    "expected_escaped_defects": "22.97",
                    "verdict": "high_escape_risk",
                },
            ),
            (
                ("500", "50", "100", "5"),
                {
                    "lambda": "0.5000",
                    "acceptance_probability_pct": "100.00",
                    "expected_escaped_defects": "4.50",
                    "verdict": "escape_expected",
                },
            ),
            (
                ("100", "80", "100", "2"),
                {
                    "acceptance_probability_pct": "95.26",
                    "expected_escaped_defects": "0.19",
                    "verdict": "contained",
                },
            ),
        ],
    )
    + calc_table(
        "rework-capacity-plan",
        ("open_pieces", "minutes_per_piece", "operators", "target_days"),
        [
            (
                ("600", "12", "2", "5"),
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
                ("600", "12", "4", "5"),
                {
                    "capacity_pieces_per_day": "128.00",
                    "days_to_clear": "4.69",
                    "operators_required_for_target": 4,
                    "verdict": "capacity_ok",
                },
            ),
        ],
    )
    + calc_table(
        "inspection-staffing",
        ("lots_per_day", "sample_size", "minutes_per_piece", "available_inspectors"),
        [
            (
                ("20", "80", "0.5", "2"),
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
                ("20", "80", "0.5", "3"),
                {
                    "inspectors_required": 3,
                    "minutes_per_available_inspector": "267",
                    "verdict": "staffed",
                },
            ),
            (
                ("0", "80", "0.5", "0"),
                {
                    "pieces_per_day": 0,
                    "inspectors_required": 0,
                    "minutes_per_available_inspector": None,
                    "verdict": "staffed",
                },
            ),
        ],
    )
    + calc_table(
        "quality-cost-ratio",
        (
            "prevention_cents",
            "appraisal_cents",
            "internal_failure_cents",
            "external_failure_cents",
            "revenue_cents",
        ),
        [
            (
                ("100000", "200000", "400000", "300000", "20000000"),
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
                ("300000", "300000", "200000", "200000", "20000000"),
                {
                    "failure_share_pct": "40.00",
                    "prevention_share_pct": "30.00",
                    "verdict": "balanced_quality_spend",
                },
            ),
            (
                ("50000", "450000", "250000", "250000", "20000000"),
                {
                    "failure_share_pct": "50.00",
                    "prevention_share_pct": "5.00",
                    "verdict": "prevention_light",
                },
            ),
        ],
    )
)


@calc_cases(QUALITY_ANALYTICS_CASES, "quality")
def test_quality_analytics_calculator_exact_outcomes() -> None:
    pass


QUALITY_ANALYTICS_REFUSALS = [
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


@calc_refusals(QUALITY_ANALYTICS_REFUSALS)
def test_quality_analytics_calculator_refusals() -> None:
    pass
