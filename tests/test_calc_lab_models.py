"""Exact outcomes for laboratory calculators.

Pins derive from the stated bases: regain as water over oven-dry
mass, evenness CV as deviation over mean, seam efficiency against
fabric strength, weakest-button and zipper margins against stated
limits, rub grades judged dry and wet separately, and delta-E as
the root of squared CIELAB component differences with direction.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

LAB_CASES = [
    (
        "moisture-regain",
        {"conditioned_mass_g": "1085", "oven_dry_mass_g": "1000"},
        {
            "regain_pct": "8.50",
            "moisture_content_pct": "7.83",
            "corrected_mass_g": "1085.00",
            "mass_difference_g": "0.00",
            "verdict": "regain_at_target",
        },
    ),
    (
        "moisture-regain",
        {"conditioned_mass_g": "1120", "oven_dry_mass_g": "1000"},
        {
            "regain_pct": "12.00",
            "moisture_content_pct": "10.71",
            "mass_difference_g": "35.00",
            "verdict": "regain_off_target",
        },
    ),
    (
        "yarn-evenness-cv",
        {"mean_tex": "20", "std_dev_tex": "2.4"},
        {"cv_pct": "12.00", "margin_pct_points": "2.00", "verdict": "evenness_within_limit"},
    ),
    (
        "yarn-evenness-cv",
        {"mean_tex": "20", "std_dev_tex": "3.2"},
        {"cv_pct": "16.00", "margin_pct_points": "-2.00", "verdict": "evenness_over_limit"},
    ),
    (
        "seam-efficiency",
        {"seam_strength_n": "340", "fabric_strength_n": "400"},
        {
            "efficiency_pct": "85.00",
            "margin_n": "20.0",
            "fabric_margin_n": "60.0",
            "verdict": "seam_efficient",
        },
    ),
    (
        "seam-efficiency",
        {"seam_strength_n": "280", "fabric_strength_n": "400"},
        {"efficiency_pct": "70.00", "margin_n": "-40.0", "verdict": "seam_weak"},
    ),
    (
        "button-pull-strength",
        {"min_pull_force_n": "105", "samples": "20", "failures": "0"},
        {"margin_n": "15.0", "failure_rate_pct": "0.00", "verdict": "attachment_strong"},
    ),
    (
        "button-pull-strength",
        {"min_pull_force_n": "120", "samples": "20", "failures": "1"},
        {"margin_n": "30.0", "failure_rate_pct": "5.00", "verdict": "attachment_failed"},
    ),
    (
        "zipper-strength-margin",
        {
            "crosswise_strength_n": "650",
            "required_crosswise_n": "500",
            "slider_pull_n": "8",
            "max_slider_pull_n": "10",
        },
        {
            "crosswise_margin_n": "150.0",
            "crosswise_margin_pct": "30.00",
            "slider_margin_n": "2.0",
            "slider_share_of_max_pct": "80.00",
            "verdict": "zipper_pass",
        },
    ),
    (
        "zipper-strength-margin",
        {
            "crosswise_strength_n": "650",
            "required_crosswise_n": "500",
            "slider_pull_n": "12",
            "max_slider_pull_n": "10",
        },
        {"slider_margin_n": "-2.0", "slider_share_of_max_pct": "120.00", "verdict": "zipper_stiff"},
    ),
    (
        "colour-rub-fastness-grade",
        {"dry_grade": "4.5", "wet_grade": "3.5"},
        {
            "dry_margin_grades": "0.5",
            "wet_margin_grades": "0.5",
            "worst_grade": "3.5",
            "verdict": "rub_fastness_pass",
        },
    ),
    (
        "colour-rub-fastness-grade",
        {"dry_grade": "4", "wet_grade": "2.5"},
        {"wet_margin_grades": "-0.5", "worst_grade": "2.5", "verdict": "wet_rub_failed"},
    ),
    (
        "lab-dip-delta-e",
        {
            "l_standard": "50",
            "l_batch": "50.6",
            "a_standard": "10",
            "a_batch": "9.7",
            "b_standard": "-5",
            "b_batch": "-4.6",
        },
        {
            "delta_e": "0.781",
            "delta_l": "0.60",
            "delta_a": "-0.30",
            "delta_b": "0.40",
            "lightness_direction": "lighter",
            "red_green_direction": "greener",
            "yellow_blue_direction": "yellower",
            "verdict": "shade_within_tolerance",
        },
    ),
    (
        "lab-dip-delta-e",
        {
            "l_standard": "50",
            "l_batch": "48.5",
            "a_standard": "10",
            "a_batch": "11.2",
            "b_standard": "-5",
            "b_batch": "-6.1",
        },
        {
            "delta_e": "2.214",
            "delta_l": "-1.50",
            "lightness_direction": "darker",
            "red_green_direction": "redder",
            "yellow_blue_direction": "bluer",
            "verdict": "shade_outside_tolerance",
        },
    ),
]


@calc_cases(LAB_CASES, group="quality")
def test_lab_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


LAB_REFUSALS = [
    ("moisture-regain", {"conditioned_mass_g": "900", "oven_dry_mass_g": "1000"}),
    ("colour-rub-fastness-grade", {"dry_grade": "4.3", "wet_grade": "3.5"}),
    ("button-pull-strength", {"min_pull_force_n": "105", "samples": "20", "failures": "21"}),
]


@calc_refusals(LAB_REFUSALS)
def test_lab_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""
