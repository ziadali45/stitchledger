"""Exact outcomes for compliance calculators."""

from __future__ import annotations

import pytest
from tests.conftest import refused_call

from stitchledger.engine import run_calc

CASES = [
    (
        "capa-closure-rate",
        {"open_actions": "40", "closures_per_week": "5", "weeks_available": "6"},
        {
            "weeks_to_clear": "8.00",
            "whole_weeks": 8,
            "required_closures_per_week": "6.67",
            "velocity_gap_per_week": "1.67",
            "verdict": "backlog_grows",
        },
    ),
    (
        "capa-closure-rate",
        {"open_actions": "40", "closures_per_week": "8", "weeks_available": "6"},
        {"weeks_to_clear": "5.00", "velocity_gap_per_week": "-1.33", "verdict": "clears_in_time"},
    ),
    (
        "repeat-finding-risk",
        {"findings": "18", "audits": "3", "critical_findings": "2", "repeat_pairs": "1"},
        {
            "findings_per_audit": "6.00",
            "critical_share_pct": "11.11",
            "risk_score": "88.00",
            "band": "high",
            "verdict": "systemic",
        },
    ),
    (
        "repeat-finding-risk",
        {"findings": "4", "audits": "4"},
        {"findings_per_audit": "1.00", "risk_score": "10.00", "band": "low", "verdict": "healthy"},
    ),
    (
        "repeat-finding-risk",
        {"findings": "0", "audits": "2"},
        {"findings_per_audit": "0.00", "critical_share_pct": "0.00", "risk_score": "0.00"},
    ),
    (
        # ln(0.05)/ln(0.95) = 58.4, so 59 samples detect a 5% rate at
        # 95% confidence; actual detection 1 - 0.95^59 = 95.15%.
        "audit-detection-sample",
        {"population": "1000", "defect_rate_bp": "500", "confidence_bp": "9500"},
        {
            "sample_size": 59,
            "uncapped_sample": 59,
            "sample_share_pct": "5.90",
            "detection_probability_pct": "95.15",
            "verdict": "sample_suffices",
        },
    ),
    (
        "audit-detection-sample",
        {"population": "40", "defect_rate_bp": "100", "confidence_bp": "9500"},
        {
            "sample_size": 40,
            "uncapped_sample": 299,
            "sample_share_pct": "100.00",
            "verdict": "census_required",
        },
    ),
    (
        "audit-score-projection",
        {
            "open_critical": "1",
            "open_major": "1",
            "open_minor": "2",
            "overdue_actions": "1",
            "verified_actions": "1",
        },
        {
            "deduction_points": 23,
            "verified_credit": 2,
            "projected_score": 79,
            "band": "conditional",
            "points_to_pass": 6,
        },
    ),
    (
        "audit-score-projection",
        {"open_critical": "0", "open_major": "1", "open_minor": "0", "verified_actions": "3"},
        {"projected_score": 100, "band": "pass", "points_to_pass": 0},
    ),
    (
        "audit-score-projection",
        {"open_critical": "9", "open_major": "0", "open_minor": "0"},
        {"deduction_points": 108, "projected_score": 0, "band": "fail", "points_to_pass": 85},
    ),
    (
        "corrective-action-payback",
        {
            "action_cost_cents": "200000",
            "recurrence_bp": "2500",
            "incident_cost_cents": "400000",
            "horizon_years": "3",
        },
        {
            "annual_expected_loss_cents": "100000",
            "horizon_expected_loss_cents": "300000",
            "net_benefit_cents": "100000",
            "payback_years": "2.00",
            "verdict": "pays_back",
        },
    ),
    (
        "corrective-action-payback",
        {"action_cost_cents": "200000", "recurrence_bp": "500", "incident_cost_cents": "400000"},
        {"net_benefit_cents": "-140000", "payback_years": "10.00", "verdict": "insurance_only"},
    ),
    (
        "corrective-action-payback",
        {"action_cost_cents": "200000", "recurrence_bp": "0", "incident_cost_cents": "400000"},
        {"annual_expected_loss_cents": "0", "payback_years": "never"},
    ),
    (
        "finding-ageing-index",
        {"findings": "30", "workers": "500", "hours_per_finding": "6"},
        {
            "total_remediation_hours": "180.00",
            "hours_per_thousand_workers": "360.00",
            "findings_per_thousand_workers": "60.00",
            "verdict": "heavy_load",
        },
    ),
    (
        "finding-ageing-index",
        {"findings": "5", "workers": "1000", "hours_per_finding": "4"},
        {"total_remediation_hours": "20.00", "verdict": "absorbable"},
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_capa_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    result = run_calc(name, params)
    assert result["group"] == "quality"
    for key, value in expected.items():
        assert str(result[key]) == str(value), (name, key, result[key])


REFUSALS = [
    (
        "capa-closure-rate",
        {"open_actions": "40", "closures_per_week": "0", "weeks_available": "6"},
        "out_of_range",
    ),
    (
        "repeat-finding-risk",
        {"findings": "2", "audits": "1", "critical_findings": "3"},
        "bad_counts",
    ),
    ("audit-detection-sample", {"population": "100", "defect_rate_bp": "0"}, "out_of_range"),
    (
        "audit-detection-sample",
        {"population": "100", "defect_rate_bp": "500", "confidence_bp": "10000"},
        "out_of_range",
    ),
]


@pytest.mark.parametrize(("name", "params", "code"), REFUSALS)
def test_capa_calculator_refusals(name: str, params: dict[str, str], code: str) -> None:
    error = refused_call(run_calc, name, params)
    assert error.code == code
    assert error.exit_code == 2
