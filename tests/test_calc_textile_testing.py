"""Exact outcomes for textile testing calculators.

Pins derive from the stated tables and conversions: grey-scale
delta-E equivalents, Shirley rigidity 0.1 x GSM x bending length
cubed, hydrostatic pressure 9.80665 kPa per metre of head, and
per-fibre label tolerance rather than a total check.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

TEXTILE_TESTING_CASES = (
    calc_table(
        "tensile-strength-strip",
        ("breaking_force_n", "specimen_width_cm"),
        [
            (
                ("400", "5"),
                {
                    "strength_n_per_cm": "80.00",
                    "strength_lbf_per_inch": "45.68",
                    "margin_pct": "433.33",
                    "verdict": "pass",
                },
            ),
            (
                ("60", "5"),
                {"strength_n_per_cm": "12.00", "margin_pct": "-20.00", "verdict": "fail"},
            ),
        ],
    )
    + calc_table(
        "tear-strength-elmendorf",
        ("scale_reading", "pendulum_capacity_n", "plies"),
        [
            (
                ("40", "32", None),
                {"tear_force_n": "12.800", "tear_force_gf": "1305.2", "verdict": "in_range"},
            ),
            (("95", "32", None), {"tear_force_n": "30.400", "verdict": "change_pendulum"}),
            (("40", "32", "2"), {"tear_force_n": "6.400", "verdict": "in_range"}),
        ],
    )
    + calc_table(
        "seam-slippage-load",
        ("load_at_opening_n",),
        [
            (("85",), {"margin_n": "25.0", "margin_pct": "41.67", "verdict": "pass"}),
            (("45",), {"margin_n": "-15.0", "verdict": "fail"}),
        ],
    )
    + calc_table(
        "colourfastness-grade-convert",
        ("grey_scale_grade",),
        [
            (("4.5",), {"approx_delta_e": "0.8", "grade_margin": "0.5", "verdict": "pass"}),
            (("3",), {"approx_delta_e": "3.4", "grade_margin": "-1.0", "verdict": "fail"}),
        ],
    )
    + calc_table(
        "pilling-grade-assess",
        ("pilling_grade", "cycles"),
        [
            (
                ("4", "5000"),
                {"cycles_per_grade_point": "5000.00", "grade_margin": "1.0", "verdict": "pass"},
            ),
            (("2.5", "2000"), {"cycles_per_grade_point": "800.00", "verdict": "fail"}),
        ],
    )
    + calc_table(
        "abrasion-mass-loss",
        ("initial_mass_g", "final_mass_g", "cycles"),
        [
            (
                ("10", "9.7", "10000"),
                {
                    "mass_loss_g": "0.300",
                    "mass_loss_pct": "3.00",
                    "mg_per_1000_cycles": "30.000",
                    "remaining_pct": "97.00",
                    "verdict": "moderate_loss",
                },
            )
        ],
    )
    + calc_table(
        "dimensional-change",
        ("length_before_cm", "length_after_cm", "width_before_cm", "width_after_cm"),
        [
            (
                ("50", "48.5", "50", "50.5"),
                {
                    "length_change_pct": "-3.00",
                    "width_change_pct": "1.00",
                    "area_change_pct": "-2.03",
                    "worst_direction": "length",
                    "verdict": "within_tolerance",
                },
            ),
            (
                ("50", "47", "50", "50"),
                {"length_change_pct": "-6.00", "verdict": "outside_tolerance"},
            ),
        ],
    )
    + calc_table(
        "spirality-skew",
        ("skew_cm", "width_cm", "direction"),
        [
            (
                ("2", "50", None),
                {
                    "skew_pct": "4.00",
                    "twist_angle_degrees": "2.291",
                    "direction": "right",
                    "verdict": "outside_tolerance",
                },
            ),
            (
                ("1", "50", "left"),
                {"skew_pct": "2.00", "direction": "left", "verdict": "within_tolerance"},
            ),
        ],
    )
    + calc_table(
        "fabric-bending-stiffness",
        ("bending_length_cm", "gsm"),
        [
            (
                ("2.5", "180"),
                {"flexural_rigidity_mg_cm": "281.2", "drape_index": "78.05", "verdict": "standard"},
            ),
            (("5", "300"), {"flexural_rigidity_mg_cm": "3750.0", "verdict": "boardy"}),
        ],
    )
    + calc_table(
        "air-permeability-convert",
        ("air_permeability_cm3_cm2_s",),
        [
            (
                ("12",),
                {"mm_per_second": "120.00", "ft3_per_ft2_min": "23.62", "verdict": "breathable"},
            ),
            (("1",), {"mm_per_second": "10.00", "verdict": "windproof"}),
        ],
    )
    + calc_table(
        "water-repellency-spray",
        ("spray_rating",),
        [
            (("80",), {"iso_grade": "ISO 4", "wetting_pct": "20.0", "verdict": "showerproof"}),
            (("70",), {"iso_grade": "ISO 3", "verdict": "light_shower"}),
            (("30",), {"iso_grade": "ISO 1", "verdict": "not_repellent"}),
        ],
    )
    + calc_table(
        "hydrostatic-head-convert",
        ("hydrostatic_head_mm",),
        [
            (
                ("10000",),
                {
                    "pressure_kpa": "98.066",
                    "pressure_psi": "14.223",
                    "margin_pct": "900.00",
                    "verdict": "waterproof",
                },
            ),
            (("800",), {"pressure_kpa": "7.845", "margin_pct": "-20.00", "verdict": "fail"}),
        ],
    )
    + calc_table(
        "flammability-burn-rate",
        ("burn_length_mm", "burn_time_s"),
        [
            (
                ("100", "4"),
                {
                    "burn_rate_mm_s": "25.000",
                    "burn_rate_inch_s": "0.984",
                    "margin_pct": "37.50",
                    "verdict": "pass",
                },
            ),
            (("100", "2"), {"burn_rate_mm_s": "50.000", "verdict": "fail"}),
        ],
    )
    + calc_table(
        "fibre-composition-check",
        (
            "label_cotton_pct",
            "measured_cotton_pct",
            "label_polyester_pct",
            "measured_polyester_pct",
            "label_elastane_pct",
            "measured_elastane_pct",
        ),
        [
            (
                ("95", "92", "0", "3", "5", "5"),
                {
                    "measured_total_pct": "100.0",
                    "worst_deviation_pct": "3.0",
                    "verdict": "label_accurate",
                },
            ),
            (
                ("95", "88", "0", "7", "5", "5"),
                {
                    "measured_total_pct": "100.0",
                    "worst_deviation_pct": "7.0",
                    "verdict": "label_inaccurate",
                },
            ),
        ],
    )
    + calc_table(
        "martindale-endpoint-margin",
        ("cycles_to_endpoint", "spec_cycles"),
        [
            (
                ("25000", "20000"),
                {
                    "margin_cycles": 5000,
                    "margin_pct": "25.00",
                    "grade": "upholstery",
                    "verdict": "pass",
                },
            ),
            (("4000", "5000"), {"margin_cycles": -1000, "grade": "light", "verdict": "fail"}),
        ],
    )
)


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
