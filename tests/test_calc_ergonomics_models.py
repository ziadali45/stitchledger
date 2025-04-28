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
