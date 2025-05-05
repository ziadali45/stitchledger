"""Ergonomics calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

ERGONOMICS_CASES = [
    (
        "repetition-load-per-shift",
        {"repetitions_per_minute": "20", "shift_minutes": "480"},
        {"repetitions_per_shift": 9600, "verdict": "repetition_held"},
    ),
    (
        "reach-envelope-share",
        {"reach_cm": "60", "comfortable_reach_cm": "50"},
        {"reach_share_pct": "120.00", "excess_cm": "10.00", "verdict": "reach_stretched"},
    ),
    (
        "lighting-adequacy-ratio",
        {"lux_level": "600", "target_lux": "1000"},
        {"adequacy_pct": "60.00", "shortfall_lux": "400.00", "verdict": "lighting_dim"},
    ),
    (
        "rest-break-ratio",
        {"break_minutes": "60", "shift_minutes": "480"},
        {"break_share_pct": "12.50", "work_minutes": 420},
    ),
    (
        "seated-posture-share",
        {"seated_hours": "7", "shift_hours": "8"},
        {"seated_share_pct": "87.50", "verdict": "seated_long"},
    ),
    (
        "manual-handling-load",
        {"load_kg": "15", "lifts_per_hour": "40"},
        {"kg_per_hour": "600.00", "tonnes_per_shift": "4.80"},
    ),
    (
        "noise-dose-share",
        {"noise_db": "88", "exposure_hours": "4"},
        {"dose_pct": "100.00", "allowed_hours": "4.00", "verdict": "noise_held"},
    ),
    (
        "heat-stress-index",
        {"temperature_c": "32", "humidity_bp": "8000"},
        {"heat_index_c": "36.00", "verdict": "heat_high"},
    ),
    (
        "bench-height-fit",
        {"bench_height_cm": "95", "elbow_height_cm": "105"},
        {"offset_cm": "-10.00", "verdict": "bench_misfit"},
    ),
    (
        "pedal-cycle-load",
        {"pedal_cycles_per_minute": "15", "shift_minutes": "480"},
        {"cycles_per_shift": 7200, "verdict": "pedal_held"},
    ),
    (
        "visual-distance-fit",
        {"eye_distance_cm": "30", "target_distance_cm": "40"},
        {"distance_share_pct": "75.00", "verdict": "distance_close"},
    ),
    (
        "job-rotation-coverage",
        {"rotation_stations": "4", "operators": "6", "shift_minutes": "480"},
        {"minutes_per_station": "120.00", "verdict": "rotation_held"},
    ),
]

ERGONOMICS_REFUSALS = [
    ("rest-break-ratio", {"break_minutes": "500", "shift_minutes": "480"}),
    ("seated-posture-share", {"seated_hours": "9", "shift_hours": "8"}),
]


@calc_cases(ERGONOMICS_CASES, "quality")
def test_ergonomics_cases() -> None:
    pass


@calc_refusals(ERGONOMICS_REFUSALS)
def test_ergonomics_refusals() -> None:
    pass
