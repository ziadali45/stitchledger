"""Fire-safety calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

FIRE_CASES = [
    (
        "sprinkler-density",
        {"area_m2": "1000", "density_l_min_m2": "5", "heads": "100"},
        {"demand_l_min": "5000.00", "flow_per_head_l_min": "50.00", "verdict": "demand_high"},
    ),
    (
        "extinguisher-coverage",
        {"area_m2": "900", "coverage_per_unit_m2": "200", "units": "4"},
        {"required_units": 5, "shortfall_units": 1, "verdict": "extinguishers_short"},
    ),
    (
        "evacuation-flow-time",
        {"occupants": "600", "exit_width_m": "3", "flow_per_m_min": "80"},
        {"flow_minutes": "2.50", "required_width_m": "3.75", "verdict": "evacuation_slow"},
    ),
    (
        "smoke-vent-area",
        {"floor_area_m2": "2000", "vent_ratio_bp": "250", "vents": "10"},
        {"vent_area_m2": "50.00", "area_per_vent_m2": "5.00"},
    ),
    (
        "fire-load-density",
        {"combustible_kg": "5000", "calorific_mj_kg": "18", "area_m2": "500"},
        {"density_mj_m2": "180.00", "verdict": "fire_load_moderate"},
    ),
    (
        "emergency-light-duration",
        {"battery_ah": "24", "load_w": "60", "voltage": "12"},
        {"duration_hours": "4.80", "margin_hours": "1.80", "verdict": "duration_held"},
    ),
    (
        "evacuation-travel-time",
        {"distance_m": "60", "speed_m_min": "60", "doors": "4"},
        {"travel_minutes": "1.00", "verdict": "travel_long"},
    ),
    (
        "sprinkler-tank-duration",
        {"tank_litres": "90000", "demand_l_min": "1500", "reserve_minutes": "60"},
        {"duration_minutes": "60.00", "margin_litres": "0.00", "verdict": "tank_held"},
    ),
    (
        "fabric-ignition-margin",
        {"fabric_kg": "2000", "ignition_temp_c": "250", "ambient_c": "45"},
        {"margin_c": "205.00", "verdict": "ignition_distant"},
    ),
    (
        "fire-drill-coverage",
        {"workers": "500", "trained": "40", "drills_per_year": "4"},
        {"trained_pct": "8.00", "verdict": "coverage_thin"},
    ),
    (
        "hose-reel-reach",
        {"hose_length_m": "30", "pressure_bar": "6", "nozzle_mm": "19"},
        {"jet_reach_m": "11.40", "protected_radius_m": "41.40"},
    ),
    (
        "smoke-detector-density",
        {"detectors": "20", "area_m2": "2000", "spacing_m": "10"},
        {"area_per_detector_m2": "100.00", "required_detectors": 20, "verdict": "detection_dense"},
    ),
]

FIRE_REFUSALS = [
    ("sprinkler-density", {"area_m2": "0", "density_l_min_m2": "5", "heads": "100"}),
    ("evacuation-flow-time", {"occupants": "600", "exit_width_m": "0", "flow_per_m_min": "80"}),
    ("fire-drill-coverage", {"workers": "100", "trained": "120", "drills_per_year": "4"}),
]


@calc_cases(FIRE_CASES, "quality")
def test_fire_safety_cases() -> None:
    pass


@calc_refusals(FIRE_REFUSALS)
def test_fire_safety_refusals() -> None:
    pass
