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
    (
        "measurement-bias-share",
        {"bias": "0.15", "tolerance_width": "1.0"},
        {"bias_share_pct": "15.00", "verdict": "bias_large"},
    ),
    (
        "gauge-study-workload",
        {"operators": "3", "parts": "10", "trials": "3", "minutes_per_measurement": "2"},
        {"measurements": 90, "labour_hours": "3.00"},
    ),
    (
        "instrument-drift-projection",
        {"drift_per_month": "0.02", "tolerance_width": "1.0", "months": "6"},
        {"total_drift": "0.1200", "drift_share_pct": "12.00", "verdict": "drift_held"},
    ),
    (
        "process-capability-index",
        {"spec_low": "9", "spec_high": "11", "process_mean": "10", "process_sd": "0.25"},
        {"cpk": "1.3333", "verdict": "capable"},
    ),
    (
        "defects-per-million-opportunities",
        {"defects": "50", "units": "1000", "opportunities_per_unit": "20"},
        {"dpmo": "2500.00", "verdict": "dpmo_held"},
    ),
    (
        "first-pass-yield-rate",
        {"first_pass": "920", "total": "1000"},
        {"first_pass_yield_pct": "92.00", "rework_units": 80},
    ),
]

METROLOGY_REFUSALS = [
    ("tolerance-consumption", {"measured": "10", "tolerance_low": "11", "tolerance_high": "10"}),
    ("gauge-repeatability-share", {"repeatability_sd": "0", "process_sd": "0.4"}),
    ("first-pass-yield-rate", {"first_pass": "1100", "total": "1000"}),
]


@calc_cases(METROLOGY_CASES, "quality")
def test_metrology_cases() -> None:
    pass


@calc_refusals(METROLOGY_REFUSALS)
def test_metrology_refusals() -> None:
    pass
