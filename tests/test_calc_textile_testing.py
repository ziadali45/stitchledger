"""Exact outcomes for textile testing calculators.

Pins derive from the stated tables and conversions: grey-scale
delta-E equivalents, Shirley rigidity 0.1 x GSM x bending length
cubed, hydrostatic pressure 9.80665 kPa per metre of head, and
per-fibre label tolerance rather than a total check.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

TEXTILE_TESTING_CASES = [
    (
        "tensile-strength-strip",
        {"breaking_force_n": "400", "specimen_width_cm": "5"},
        {
            "strength_n_per_cm": "80.00",
            "strength_lbf_per_inch": "45.68",
            "margin_pct": "433.33",
            "verdict": "pass",
        },
    ),
    (
        "tensile-strength-strip",
        {"breaking_force_n": "60", "specimen_width_cm": "5"},
        {"strength_n_per_cm": "12.00", "margin_pct": "-20.00", "verdict": "fail"},
    ),
    (
        "tear-strength-elmendorf",
        {"scale_reading": "40", "pendulum_capacity_n": "32"},
        {"tear_force_n": "12.800", "tear_force_gf": "1305.2", "verdict": "in_range"},
    ),
    (
        "tear-strength-elmendorf",
        {"scale_reading": "95", "pendulum_capacity_n": "32"},
        {"tear_force_n": "30.400", "verdict": "change_pendulum"},
    ),
    (
        "tear-strength-elmendorf",
        {"scale_reading": "40", "pendulum_capacity_n": "32", "plies": "2"},
        {"tear_force_n": "6.400", "verdict": "in_range"},
    ),
    (
        "seam-slippage-load",
        {"load_at_opening_n": "85"},
        {"margin_n": "25.0", "margin_pct": "41.67", "verdict": "pass"},
    ),
    ("seam-slippage-load", {"load_at_opening_n": "45"}, {"margin_n": "-15.0", "verdict": "fail"}),
    (
        "colourfastness-grade-convert",
        {"grey_scale_grade": "4.5"},
        {"approx_delta_e": "0.8", "grade_margin": "0.5", "verdict": "pass"},
    ),
    (
        "colourfastness-grade-convert",
        {"grey_scale_grade": "3"},
        {"approx_delta_e": "3.4", "grade_margin": "-1.0", "verdict": "fail"},
    ),
    (
        "pilling-grade-assess",
        {"pilling_grade": "4", "cycles": "5000"},
        {"cycles_per_grade_point": "5000.00", "grade_margin": "1.0", "verdict": "pass"},
    ),
    (
        "pilling-grade-assess",
        {"pilling_grade": "2.5", "cycles": "2000"},
        {"cycles_per_grade_point": "800.00", "verdict": "fail"},
    ),
    (
        "abrasion-mass-loss",
        {"initial_mass_g": "10", "final_mass_g": "9.7", "cycles": "10000"},
        {
            "mass_loss_g": "0.300",
            "mass_loss_pct": "3.00",
            "mg_per_1000_cycles": "30.000",
            "remaining_pct": "97.00",
            "verdict": "moderate_loss",
        },
    ),
    (
        "dimensional-change",
        {
            "length_before_cm": "50",
            "length_after_cm": "48.5",
            "width_before_cm": "50",
            "width_after_cm": "50.5",
        },
        {
            "length_change_pct": "-3.00",
            "width_change_pct": "1.00",
            "area_change_pct": "-2.03",
            "worst_direction": "length",
            "verdict": "within_tolerance",
        },
    ),
    (
        "dimensional-change",
        {
            "length_before_cm": "50",
            "length_after_cm": "47",
            "width_before_cm": "50",
            "width_after_cm": "50",
        },
        {"length_change_pct": "-6.00", "verdict": "outside_tolerance"},
    ),
    (
        "spirality-skew",
        {"skew_cm": "2", "width_cm": "50"},
        {
            "skew_pct": "4.00",
            "twist_angle_degrees": "2.291",
            "direction": "right",
            "verdict": "outside_tolerance",
        },
    ),
    (
        "spirality-skew",
        {"skew_cm": "1", "width_cm": "50", "direction": "left"},
        {"skew_pct": "2.00", "direction": "left", "verdict": "within_tolerance"},
    ),
    (
        "fabric-bending-stiffness",
        {"bending_length_cm": "2.5", "gsm": "180"},
        {"flexural_rigidity_mg_cm": "281.2", "drape_index": "78.05", "verdict": "standard"},
    ),
    (
        "fabric-bending-stiffness",
        {"bending_length_cm": "5", "gsm": "300"},
        {"flexural_rigidity_mg_cm": "3750.0", "verdict": "boardy"},
    ),
    (
        "air-permeability-convert",
        {"air_permeability_cm3_cm2_s": "12"},
        {"mm_per_second": "120.00", "ft3_per_ft2_min": "23.62", "verdict": "breathable"},
    ),
    (
        "air-permeability-convert",
        {"air_permeability_cm3_cm2_s": "1"},
        {"mm_per_second": "10.00", "verdict": "windproof"},
    ),
    (
        "water-repellency-spray",
        {"spray_rating": "80"},
        {"iso_grade": "ISO 4", "wetting_pct": "20.0", "verdict": "showerproof"},
    ),
    (
        "water-repellency-spray",
        {"spray_rating": "70"},
        {"iso_grade": "ISO 3", "verdict": "light_shower"},
    ),
    (
        "water-repellency-spray",
        {"spray_rating": "30"},
        {"iso_grade": "ISO 1", "verdict": "not_repellent"},
    ),
    (
        "hydrostatic-head-convert",
        {"hydrostatic_head_mm": "10000"},
        {
            "pressure_kpa": "98.066",
            "pressure_psi": "14.223",
            "margin_pct": "900.00",
            "verdict": "waterproof",
        },
    ),
    (
        "hydrostatic-head-convert",
        {"hydrostatic_head_mm": "800"},
        {"pressure_kpa": "7.845", "margin_pct": "-20.00", "verdict": "fail"},
    ),
    (
        "flammability-burn-rate",
        {"burn_length_mm": "100", "burn_time_s": "4"},
        {
            "burn_rate_mm_s": "25.000",
            "burn_rate_inch_s": "0.984",
            "margin_pct": "37.50",
            "verdict": "pass",
        },
    ),
    (
        "flammability-burn-rate",
        {"burn_length_mm": "100", "burn_time_s": "2"},
        {"burn_rate_mm_s": "50.000", "verdict": "fail"},
    ),
    (
        "fibre-composition-check",
        {
            "label_cotton_pct": "95",
            "measured_cotton_pct": "92",
            "label_polyester_pct": "0",
            "measured_polyester_pct": "3",
            "label_elastane_pct": "5",
            "measured_elastane_pct": "5",
        },
        {"measured_total_pct": "100.0", "worst_deviation_pct": "3.0", "verdict": "label_accurate"},
    ),
    (
        "fibre-composition-check",
        {
            "label_cotton_pct": "95",
            "measured_cotton_pct": "88",
            "label_polyester_pct": "0",
            "measured_polyester_pct": "7",
            "label_elastane_pct": "5",
            "measured_elastane_pct": "5",
        },
        {
            "measured_total_pct": "100.0",
            "worst_deviation_pct": "7.0",
            "verdict": "label_inaccurate",
        },
    ),
    (
        "martindale-endpoint-margin",
        {"cycles_to_endpoint": "25000", "spec_cycles": "20000"},
        {"margin_cycles": 5000, "margin_pct": "25.00", "grade": "upholstery", "verdict": "pass"},
    ),
    (
        "martindale-endpoint-margin",
        {"cycles_to_endpoint": "4000", "spec_cycles": "5000"},
        {"margin_cycles": -1000, "grade": "light", "verdict": "fail"},
    ),
]


@calc_cases(TEXTILE_TESTING_CASES, group="quality")
def test_textile_testing_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


TEXTILE_TESTING_REFUSALS = [
    ("tensile-strength-strip", {"breaking_force_n": "0", "specimen_width_cm": "5"}),
    ("tear-strength-elmendorf", {"scale_reading": "120", "pendulum_capacity_n": "32"}),
    ("colourfastness-grade-convert", {"grey_scale_grade": "4.2"}),
    ("pilling-grade-assess", {"pilling_grade": "6", "cycles": "5000"}),
    ("abrasion-mass-loss", {"initial_mass_g": "10", "final_mass_g": "11", "cycles": "1000"}),
    ("water-repellency-spray", {"spray_rating": "120"}),
    ("spirality-skew", {"skew_cm": "1", "width_cm": "50", "direction": "sideways"}),
    (
        "fibre-composition-check",
        {
            "label_cotton_pct": "120",
            "measured_cotton_pct": "92",
            "label_polyester_pct": "0",
            "measured_polyester_pct": "3",
        },
    ),
]


@calc_refusals(TEXTILE_TESTING_REFUSALS)
def test_textile_testing_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""
