"""Metrology calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

METROLOGY_CASES = [
    (
        "gauge-repeatability-share",
        {"repeatability_sd": "0.3", "process_sd": "0.4"},
        {"gauge_share_pct": "36.00", "total_sd": "0.5000", "verdict": "gauge_noisy"},
    ),
    (
        "measurement-uncertainty-budget",
        {"uncertainty": "0.2", "tolerance_width": "1.0"},
        {"uncertainty_share_pct": "20.00", "usable_tolerance": "0.6000"},
    ),
    (
        "calibration-workload",
        {"instruments": "50", "interval_days": "90", "calibration_minutes": "30"},
        {"labour_hours_per_year": "101.39", "verdict": "calibration_heavy"},
    ),
    (
        "tolerance-consumption",
        {"measured": "10.5", "tolerance_low": "10", "tolerance_high": "11"},
        {"position_pct": "50.00", "verdict": "centred"},
    ),
    (
        "mean-measurement-error",
        {"sample_sd": "2", "sample_size": "16"},
        {"standard_error": "0.5000", "margin_95": "1.0000"},
    ),
    (
        "instrument-resolution-adequacy",
        {"resolution": "0.1", "tolerance_width": "2"},
        {"discrimination_ratio": "20.00", "verdict": "resolution_adequate"},
    ),
]

METROLOGY_REFUSALS = [
    ("tolerance-consumption", {"measured": "10", "tolerance_low": "11", "tolerance_high": "10"}),
    ("gauge-repeatability-share", {"repeatability_sd": "0", "process_sd": "0.4"}),
]


@calc_cases(METROLOGY_CASES, "quality")
def test_metrology_cases() -> None:
    pass


@calc_refusals(METROLOGY_REFUSALS)
def test_metrology_refusals() -> None:
    pass
