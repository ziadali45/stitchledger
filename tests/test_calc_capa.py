"""Exact outcomes for compliance calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

CAPA_CASES = (
    calc_table(
        "capa-closure-rate",
        ("open_actions", "closures_per_week", "weeks_available"),
        [
            (
                ("40", "5", "6"),
                {
                    "weeks_to_clear": "8.00",
                    "whole_weeks": 8,
                    "required_closures_per_week": "6.67",
                    "velocity_gap_per_week": "1.67",
                    "verdict": "backlog_grows",
                },
            ),
            (
                ("40", "8", "6"),
                {
                    "weeks_to_clear": "5.00",
                    "velocity_gap_per_week": "-1.33",
                    "verdict": "clears_in_time",
                },
            ),
        ],
    )
    + calc_table(
        "repeat-finding-risk",
        ("findings", "audits", "critical_findings", "repeat_pairs"),
        [
            (
                ("18", "3", "2", "1"),
                {
                    "findings_per_audit": "6.00",
                    "critical_share_pct": "11.11",
                    "risk_score": "88.00",
                    "band": "high",
                    "verdict": "systemic",
                },
            ),
            (
                ("4", "4", None, None),
                {
                    "findings_per_audit": "1.00",
                    "risk_score": "10.00",
                    "band": "low",
                    "verdict": "healthy",
                },
            ),
            (
                ("0", "2", None, None),
                {"findings_per_audit": "0.00", "critical_share_pct": "0.00", "risk_score": "0.00"},
            ),
        ],
    )
    + calc_table(
        "audit-detection-sample",
        ("population", "defect_rate_bp", "confidence_bp"),
        [
            (
                ("1000", "500", "9500"),
                {
                    "sample_size": 59,
                    "uncapped_sample": 59,
                    "sample_share_pct": "5.90",
                    "detection_probability_pct": "95.15",
                    "verdict": "sample_suffices",
                },
            ),
            (
                ("40", "100", "9500"),
                {
                    "sample_size": 40,
                    "uncapped_sample": 299,
                    "sample_share_pct": "100.00",
                    "verdict": "census_required",
                },
            ),
        ],
    )
    + calc_table(
        "audit-score-projection",
        ("open_critical", "open_major", "open_minor", "overdue_actions", "verified_actions"),
        [
            (
                ("1", "1", "2", "1", "1"),
                {
                    "deduction_points": 23,
                    "verified_credit": 2,
                    "projected_score": 79,
                    "band": "conditional",
                    "points_to_pass": 6,
                },
            ),
            (
                ("0", "1", "0", None, "3"),
                {"projected_score": 100, "band": "pass", "points_to_pass": 0},
            ),
            (
                ("9", "0", "0", None, None),
                {
                    "deduction_points": 108,
                    "projected_score": 0,
                    "band": "fail",
                    "points_to_pass": 85,
                },
            ),
        ],
    )
    + calc_table(
        "corrective-action-payback",
        ("action_cost_cents", "recurrence_bp", "incident_cost_cents", "horizon_years"),
        [
            (
                ("200000", "2500", "400000", "3"),
                {
                    "annual_expected_loss_cents": "100000",
                    "horizon_expected_loss_cents": "300000",
                    "net_benefit_cents": "100000",
                    "payback_years": "2.00",
                    "verdict": "pays_back",
                },
            ),
            (
                ("200000", "500", "400000", None),
                {
                    "net_benefit_cents": "-140000",
                    "payback_years": "10.00",
                    "verdict": "insurance_only",
                },
            ),
            (
                ("200000", "0", "400000", None),
                {"annual_expected_loss_cents": "0", "payback_years": "never"},
            ),
        ],
    )
    + calc_table(
        "finding-ageing-index",
        ("findings", "workers", "hours_per_finding"),
        [
            (
                ("30", "500", "6"),
                {
                    "total_remediation_hours": "180.00",
                    "hours_per_thousand_workers": "360.00",
                    "findings_per_thousand_workers": "60.00",
                    "verdict": "heavy_load",
                },
            ),
            (("5", "1000", "4"), {"total_remediation_hours": "20.00", "verdict": "absorbable"}),
        ],
    )
)


@calc_cases(CAPA_CASES, "quality")
def test_capa_calculator_exact_outcomes() -> None:
    pass


CAPA_REFUSALS = [
    ("capa-closure-rate", {"open_actions": "40", "closures_per_week": "0", "weeks_available": "6"}),
    (
        "repeat-finding-risk",
        {"findings": "2", "audits": "1", "critical_findings": "3"},
        "bad_counts",
    ),
    ("audit-detection-sample", {"population": "100", "defect_rate_bp": "0"}),
    (
        "audit-detection-sample",
        {"population": "100", "defect_rate_bp": "500", "confidence_bp": "10000"},
    ),
]


@calc_refusals(CAPA_REFUSALS)
def test_capa_calculator_refusals() -> None:
    pass
