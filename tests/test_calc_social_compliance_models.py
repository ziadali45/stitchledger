"""Exact outcomes for social compliance calculators.

Pins derive from the stated bases: wage gap times headcount,
overtime averaged per worker against cap, injury rates per million
exposure hours, closure nested inside raised counts, and evacuation
margin signed against target.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

SOCIAL_CASES = (
    calc_table(
        "living-wage-gap",
        ("monthly_wage_cents", "living_wage_cents", "workers"),
        [
            (
                ("18000", "22000", "500"),
                {
                    "gap_per_worker_cents": 4000,
                    "wage_vs_benchmark_pct": "81.82",
                    "monthly_cost_to_close_cents": 2000000,
                    "annual_cost_to_close_cents": 24000000,
                    "verdict": "below_living_wage",
                },
            ),
            (
                ("23000", "22000", "500"),
                {
                    "gap_per_worker_cents": 0,
                    "headroom_per_worker_cents": 1000,
                    "verdict": "living_wage_met",
                },
            ),
        ],
    )
    + calc_table(
        "overtime-cap-compliance",
        ("overtime_hours", "workers"),
        [
            (
                ("9000", "500"),
                {
                    "overtime_per_worker": "18.00",
                    "utilisation_of_cap_pct": "150.00",
                    "excess_hours": "3000.00",
                    "extra_workers_at_cap": 250,
                    "verdict": "cap_exceeded",
                },
            ),
            (
                ("4000", "500"),
                {"overtime_per_worker": "8.00", "excess_hours": "0.00", "verdict": "within_cap"},
            ),
        ],
    )
    + calc_table(
        "rest-day-compliance",
        ("workers", "workers_without_rest_day"),
        [
            (
                ("500", "60"),
                {
                    "share_without_rest_pct": "12.00",
                    "compliant_workers": 440,
                    "expected_rest_days_per_worker": "4.00",
                    "pattern": "systemic",
                    "verdict": "rest_day_breach",
                },
            ),
            (
                ("500", "0"),
                {"share_without_rest_pct": "0.00", "pattern": "none", "verdict": "rest_days_met"},
            ),
        ],
    )
    + calc_table(
        "weekly-hours-average",
        ("total_hours", "workers", "weeks"),
        [
            (
                ("130000", "500", "4"),
                {
                    "average_weekly_hours": "65.00",
                    "utilisation_of_ceiling_pct": "108.33",
                    "excess_hours_per_worker_week": "5.00",
                    "verdict": "ceiling_exceeded",
                },
            ),
            (
                ("100000", "500", "4"),
                {"average_weekly_hours": "50.00", "verdict": "within_ceiling"},
            ),
        ],
    )
    + calc_table(
        "grievance-resolution-rate",
        ("raised", "resolved", "resolved_within_target", "avg_resolution_days"),
        [
            (
                ("120", "110", "95", "9"),
                {
                    "open_grievances": 10,
                    "closure_rate_pct": "91.67",
                    "within_target_pct": "86.36",
                    "late_resolutions": 15,
                    "verdict": "mechanism_healthy",
                },
            ),
            (
                ("120", "60", "30", "30"),
                {"open_grievances": 60, "closure_rate_pct": "50.00", "verdict": "backlog_present"},
            ),
        ],
    )
    + calc_table(
        "injury-frequency-rate",
        ("lost_time_injuries", "hours_worked"),
        [
            (
                ("6", "1000000"),
                {
                    "ltifr_per_million_hours": "6.00",
                    "injuries_at_benchmark": "5.00",
                    "excess_injuries": "1.00",
                    "hours_per_injury": "166666.67",
                    "verdict": "above_benchmark",
                },
            ),
            (("2", "1000000"), {"ltifr_per_million_hours": "2.00", "verdict": "within_benchmark"}),
        ],
    )
    + calc_table(
        "injury-severity-rate",
        ("days_lost", "hours_worked", "lost_time_injuries"),
        [
            (
                ("180", "1000000", "6"),
                {
                    "severity_rate_per_million_hours": "180.00",
                    "avg_days_per_injury": "30.00",
                    "verdict": "severe",
                },
            ),
            (("12", "1000000", "6"), {"avg_days_per_injury": "2.00", "verdict": "minor"}),
        ],
    )
    + calc_table(
        "near-miss-reporting-ratio",
        ("near_misses", "lost_time_injuries"),
        [
            (("90", "6"), {"near_misses_per_injury": "15.00", "verdict": "reporting_healthy"}),
            (
                ("20", "6"),
                {
                    "near_misses_per_injury": "3.33",
                    "near_misses_needed_for_target": 40,
                    "verdict": "under_reporting",
                },
            ),
        ],
    )
    + calc_table(
        "training-coverage-gap",
        ("workers", "trained_workers", "training_hours"),
        [
            (
                ("500", "450", "1800"),
                {
                    "coverage_pct": "90.00",
                    "untrained_workers": 50,
                    "hours_per_trained_worker": "4.00",
                    "verdict": "coverage_gap",
                },
            )
        ],
    )
    + calc_table(
        "ppe-issue-compliance",
        ("workers", "issued_ppe", "replacement_due"),
        [
            (
                ("500", "480", "30"),
                {
                    "issued_pct": "96.00",
                    "effective_coverage_pct": "90.00",
                    "never_issued": 20,
                    "workers_unprotected": 50,
                    "verdict": "ppe_gap",
                },
            )
        ],
    )
    + calc_table(
        "fire-drill-evacuation-margin",
        ("occupants", "evacuation_minutes", "exit_width_m"),
        [
            (
                ("800", "4.5", "8"),
                {
                    "margin_minutes": "-1.50",
                    "occupants_per_exit_metre": "100.00",
                    "flow_occupants_per_minute": "177.78",
                    "required_flow_per_minute": "266.67",
                    "verdict": "evacuation_overrun",
                },
            ),
            (("800", "2.5", "8"), {"margin_minutes": "0.50", "verdict": "within_target"}),
        ],
    )
    + calc_table(
        "audit-finding-closure-rate",
        ("findings", "closed", "closed_on_time", "overdue_critical"),
        [
            (
                ("40", "38", "30", "0"),
                {
                    "open_findings": 2,
                    "closure_rate_pct": "95.00",
                    "on_time_pct": "78.95",
                    "verdict": "closure_healthy",
                },
            ),
            (
                ("40", "38", "30", "1"),
                {"closure_rate_pct": "95.00", "overdue_critical": 1, "verdict": "critical_overdue"},
            ),
        ],
    )
    + calc_table(
        "wage-payment-timeliness",
        ("payrolls", "on_time_payrolls", "workers", "avg_delay_days"),
        [
            (
                ("12", "10", "500", "3"),
                {
                    "on_time_pct": "83.33",
                    "late_payrolls": 2,
                    "worker_days_of_delay": "3000.00",
                    "verdict": "late_payment",
                },
            )
        ],
    )
    + calc_table(
        "maternity-return-rate",
        ("maternity_leavers", "returned", "retained_6_months"),
        [
            (
                ("50", "45", "40"),
                {
                    "return_rate_pct": "90.00",
                    "retention_6_month_pct": "88.89",
                    "still_employed_pct": "80.00",
                    "verdict": "return_healthy",
                },
            ),
            (
                ("50", "30", "20"),
                {
                    "return_rate_pct": "60.00",
                    "not_returned": 20,
                    "left_within_6_months": 10,
                    "verdict": "return_gap",
                },
            ),
        ],
    )
)


@calc_cases(SOCIAL_CASES, group="quality")
def test_social_compliance_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


SOCIAL_REFUSALS = [
    ("rest-day-compliance", {"workers": "100", "workers_without_rest_day": "101"}),
    (
        "grievance-resolution-rate",
        {
            "raised": "10",
            "resolved": "11",
            "resolved_within_target": "5",
            "avg_resolution_days": "3",
        },
    ),
    ("injury-severity-rate", {"days_lost": "5", "hours_worked": "1000", "lost_time_injuries": "0"}),
    ("training-coverage-gap", {"workers": "100", "trained_workers": "101", "training_hours": "10"}),
    ("ppe-issue-compliance", {"workers": "100", "issued_ppe": "90", "replacement_due": "91"}),
    (
        "maternity-return-rate",
        {"maternity_leavers": "10", "returned": "8", "retained_6_months": "9"},
    ),
]


@calc_refusals(SOCIAL_REFUSALS)
def test_social_compliance_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""
