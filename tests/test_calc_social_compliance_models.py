"""Exact outcomes for social compliance calculators.

Pins derive from the stated bases: wage gap times headcount,
overtime averaged per worker against cap, injury rates per million
exposure hours, closure nested inside raised counts, and evacuation
margin signed against target.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

SOCIAL_CASES = [
    (
        "living-wage-gap",
        {"monthly_wage_cents": "18000", "living_wage_cents": "22000", "workers": "500"},
        {
            "gap_per_worker_cents": 4000,
            "wage_vs_benchmark_pct": "81.82",
            "monthly_cost_to_close_cents": 2000000,
            "annual_cost_to_close_cents": 24000000,
            "verdict": "below_living_wage",
        },
    ),
    (
        "living-wage-gap",
        {"monthly_wage_cents": "23000", "living_wage_cents": "22000", "workers": "500"},
        {
            "gap_per_worker_cents": 0,
            "headroom_per_worker_cents": 1000,
            "verdict": "living_wage_met",
        },
    ),
    (
        "overtime-cap-compliance",
        {"overtime_hours": "9000", "workers": "500"},
        {
            "overtime_per_worker": "18.00",
            "utilisation_of_cap_pct": "150.00",
            "excess_hours": "3000.00",
            "extra_workers_at_cap": 250,
            "verdict": "cap_exceeded",
        },
    ),
    (
        "overtime-cap-compliance",
        {"overtime_hours": "4000", "workers": "500"},
        {"overtime_per_worker": "8.00", "excess_hours": "0.00", "verdict": "within_cap"},
    ),
    (
        "rest-day-compliance",
        {"workers": "500", "workers_without_rest_day": "60"},
        {
            "share_without_rest_pct": "12.00",
            "compliant_workers": 440,
            "expected_rest_days_per_worker": "4.00",
            "pattern": "systemic",
            "verdict": "rest_day_breach",
        },
    ),
    (
        "rest-day-compliance",
        {"workers": "500", "workers_without_rest_day": "0"},
        {"share_without_rest_pct": "0.00", "pattern": "none", "verdict": "rest_days_met"},
    ),
    (
        "weekly-hours-average",
        {"total_hours": "130000", "workers": "500", "weeks": "4"},
        {
            "average_weekly_hours": "65.00",
            "utilisation_of_ceiling_pct": "108.33",
            "excess_hours_per_worker_week": "5.00",
            "verdict": "ceiling_exceeded",
        },
    ),
    (
        "weekly-hours-average",
        {"total_hours": "100000", "workers": "500", "weeks": "4"},
        {"average_weekly_hours": "50.00", "verdict": "within_ceiling"},
    ),
    (
        "grievance-resolution-rate",
        {
            "raised": "120",
            "resolved": "110",
            "resolved_within_target": "95",
            "avg_resolution_days": "9",
        },
        {
            "open_grievances": 10,
            "closure_rate_pct": "91.67",
            "within_target_pct": "86.36",
            "late_resolutions": 15,
            "verdict": "mechanism_healthy",
        },
    ),
    (
        "grievance-resolution-rate",
        {
            "raised": "120",
            "resolved": "60",
            "resolved_within_target": "30",
            "avg_resolution_days": "30",
        },
        {"open_grievances": 60, "closure_rate_pct": "50.00", "verdict": "backlog_present"},
    ),
    (
        "injury-frequency-rate",
        {"lost_time_injuries": "6", "hours_worked": "1000000"},
        {
            "ltifr_per_million_hours": "6.00",
            "injuries_at_benchmark": "5.00",
            "excess_injuries": "1.00",
            "hours_per_injury": "166666.67",
            "verdict": "above_benchmark",
        },
    ),
    (
        "injury-frequency-rate",
        {"lost_time_injuries": "2", "hours_worked": "1000000"},
        {"ltifr_per_million_hours": "2.00", "verdict": "within_benchmark"},
    ),
    (
        "injury-severity-rate",
        {"days_lost": "180", "hours_worked": "1000000", "lost_time_injuries": "6"},
        {
            "severity_rate_per_million_hours": "180.00",
            "avg_days_per_injury": "30.00",
            "verdict": "severe",
        },
    ),
    (
        "injury-severity-rate",
        {"days_lost": "12", "hours_worked": "1000000", "lost_time_injuries": "6"},
        {"avg_days_per_injury": "2.00", "verdict": "minor"},
    ),
    (
        "near-miss-reporting-ratio",
        {"near_misses": "90", "lost_time_injuries": "6"},
        {"near_misses_per_injury": "15.00", "verdict": "reporting_healthy"},
    ),
    (
        "near-miss-reporting-ratio",
        {"near_misses": "20", "lost_time_injuries": "6"},
        {
            "near_misses_per_injury": "3.33",
            "near_misses_needed_for_target": 40,
            "verdict": "under_reporting",
        },
    ),
    (
        "training-coverage-gap",
        {"workers": "500", "trained_workers": "450", "training_hours": "1800"},
        {
            "coverage_pct": "90.00",
            "untrained_workers": 50,
            "hours_per_trained_worker": "4.00",
            "verdict": "coverage_gap",
        },
    ),
    (
        "ppe-issue-compliance",
        {"workers": "500", "issued_ppe": "480", "replacement_due": "30"},
        {
            "issued_pct": "96.00",
            "effective_coverage_pct": "90.00",
            "never_issued": 20,
            "workers_unprotected": 50,
            "verdict": "ppe_gap",
        },
    ),
    (
        "fire-drill-evacuation-margin",
        {"occupants": "800", "evacuation_minutes": "4.5", "exit_width_m": "8"},
        {
            "margin_minutes": "-1.50",
            "occupants_per_exit_metre": "100.00",
            "flow_occupants_per_minute": "177.78",
            "required_flow_per_minute": "266.67",
            "verdict": "evacuation_overrun",
        },
    ),
    (
        "fire-drill-evacuation-margin",
        {"occupants": "800", "evacuation_minutes": "2.5", "exit_width_m": "8"},
        {"margin_minutes": "0.50", "verdict": "within_target"},
    ),
    (
        "audit-finding-closure-rate",
        {"findings": "40", "closed": "38", "closed_on_time": "30", "overdue_critical": "0"},
        {
            "open_findings": 2,
            "closure_rate_pct": "95.00",
            "on_time_pct": "78.95",
            "verdict": "closure_healthy",
        },
    ),
    (
        "audit-finding-closure-rate",
        {"findings": "40", "closed": "38", "closed_on_time": "30", "overdue_critical": "1"},
        {"closure_rate_pct": "95.00", "overdue_critical": 1, "verdict": "critical_overdue"},
    ),
    (
        "wage-payment-timeliness",
        {"payrolls": "12", "on_time_payrolls": "10", "workers": "500", "avg_delay_days": "3"},
        {
            "on_time_pct": "83.33",
            "late_payrolls": 2,
            "worker_days_of_delay": "3000.00",
            "verdict": "late_payment",
        },
    ),
    (
        "maternity-return-rate",
        {"maternity_leavers": "50", "returned": "45", "retained_6_months": "40"},
        {
            "return_rate_pct": "90.00",
            "retention_6_month_pct": "88.89",
            "still_employed_pct": "80.00",
            "verdict": "return_healthy",
        },
    ),
    (
        "maternity-return-rate",
        {"maternity_leavers": "50", "returned": "30", "retained_6_months": "20"},
        {
            "return_rate_pct": "60.00",
            "not_returned": 20,
            "left_within_6_months": 10,
            "verdict": "return_gap",
        },
    ),
]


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
