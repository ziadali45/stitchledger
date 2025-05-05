"""Exact outcomes for pattern-room calculators.

Hand-derived: intake 96-72=24 over 4 darts is 6.00 each (split);
pleats 60 + 2*3*6=96 of a 150 width is 64.00%; gathers 50*2.5+3=128
cut width; ease 104-100=4 inside a 2..6 band is 4.00% of body.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

PATTERN_CASES = [
    (
        "dart-intake-distribution",
        {"hip_cm": "96", "waist_cm": "72", "darts": "4"},
        {"intake_cm": "24.00", "per_dart_cm": "6.00", "verdict": "split_darts"},
    ),
    (
        "dart-intake-distribution",
        {"hip_cm": "92", "waist_cm": "76", "darts": "4"},
        {"per_dart_cm": "4.00", "dart_point_allowance_cm": "2.00", "verdict": "balanced"},
    ),
    (
        "pleat-fabric-allowance",
        {"finished_width_cm": "60", "pleats": "6", "pleat_depth_cm": "3", "fabric_width_cm": "150"},
        {"consumed_width_cm": "96.00", "fold_cloth_cm": "36.00", "width_use_pct": "64.00"},
    ),
    (
        "pleat-fabric-allowance",
        {
            "finished_width_cm": "90",
            "pleats": "10",
            "pleat_depth_cm": "4",
            "fabric_width_cm": "150",
        },
        {"consumed_width_cm": "170.00", "verdict": "exceeds_width"},
    ),
    (
        "gather-ratio-consumption",
        {"finished_width_cm": "50", "gather_ratio": "2.5", "panels": "2"},
        {"cut_width_cm": "128.00", "total_cut_cm": "256.00", "verdict": "full_gather"},
    ),
    (
        "gather-ratio-consumption",
        {"finished_width_cm": "40", "gather_ratio": "1.5", "seam_allowance_cm": "1"},
        {"cut_width_cm": "62.00", "fullness_cloth_cm": "20.00", "verdict": "soft_gather"},
    ),
    (
        "ease-allowance-check",
        {"body_cm": "100", "garment_cm": "104", "min_ease_cm": "2", "max_ease_cm": "6"},
        {"ease_cm": "4.00", "ease_pct_of_body": "4.00", "band_width_cm": "4.00"},
    ),
    (
        "ease-allowance-check",
        {"body_cm": "100", "garment_cm": "101", "min_ease_cm": "2", "max_ease_cm": "6"},
        {"ease_cm": "1.00", "verdict": "tight"},
    ),
    (
        "ease-allowance-check",
        {"body_cm": "100", "garment_cm": "108", "min_ease_cm": "2", "max_ease_cm": "6"},
        {"ease_cm": "8.00", "verdict": "oversized"},
    ),
    (
        "sleeve-cap-ease",
        {"armhole_cm": "48", "sleeve_cap_cm": "51"},
        {"cap_ease_cm": "3.00", "ease_over_target_cm": "0.50", "verdict": "set_in"},
    ),
    (
        "sleeve-cap-ease",
        {"armhole_cm": "48", "sleeve_cap_cm": "47"},
        {"cap_ease_cm": "-1.00", "verdict": "cap_short"},
    ),
    (
        "collar-roll-allowance",
        {"neck_cm": "40", "collar_stand_cm": "3", "collar_fall_cm": "4.5"},
        {"cut_length_cm": "48.00", "roll_allowance_cm": "6.00", "verdict": "fall_covers_stand"},
    ),
    (
        "waistband-stretch-fit",
        {"waist_cm": "80", "band_rest_cm": "64", "stretch_bp": "3000"},
        {"working_stretch_pct": "25.00", "negative_ease_cm": "16.00", "verdict": "grips"},
    ),
    (
        "waistband-stretch-fit",
        {"waist_cm": "80", "band_rest_cm": "50", "stretch_bp": "3000"},
        {"working_stretch_pct": "60.00", "verdict": "overstretched"},
    ),
    (
        "hem-allowance-cost",
        {
            "hem_circumference_cm": "200",
            "hem_depth_cm": "5",
            "garments": "100",
            "fabric_price_per_m": "3.00",
        },
        {"hem_cloth_m2_per_garment": "0.2000", "hem_cost_cents_per_garment": 60},
    ),
    (
        "pocket-bag-consumption",
        {"pocket_width_cm": "16", "pocket_depth_cm": "20", "pockets": "2"},
        {"cut_area_cm2_per_pocket": "792.00", "garment_pocketing_m2": "0.1584"},
    ),
    (
        "placket-overlap-plan",
        {"placket_length_cm": "60", "overlap_cm": "3", "buttons": "7", "button_diameter_mm": "15"},
        {"button_spacing_cm": "10.00", "cover_margin_mm": "15.00", "verdict": "covered"},
    ),
    (
        "placket-overlap-plan",
        {
            "placket_length_cm": "60",
            "overlap_cm": "1.5",
            "buttons": "7",
            "button_diameter_mm": "15",
        },
        {"cover_margin_mm": "0.00", "verdict": "gapes"},
    ),
    (
        "notch-spacing-plan",
        {"seam_length_cm": "90", "notches": "8"},
        {"notch_spacing_cm": "10.00", "segments": 9, "verdict": "guided"},
    ),
    (
        "notch-spacing-plan",
        {"seam_length_cm": "40", "notches": "8"},
        {"notch_spacing_cm": "4.44", "verdict": "crowded"},
    ),
    (
        "grade-rule-stack",
        {"base_cm": "88", "grade_increment_cm": "4", "sizes": "6", "size_step": "2"},
        {"graded_cm": "96.00", "largest_cm": "108.00", "total_spread_cm": "20.00"},
    ),
    (
        "grade-rule-stack",
        {"base_cm": "88", "grade_increment_cm": "4", "sizes": "6", "size_step": "5"},
        {"graded_cm": "108.00", "verdict": "extreme_size"},
    ),
]

PATTERN_REFUSALS = [
    ("dart-intake-distribution", {"hip_cm": "72", "waist_cm": "96", "darts": "4"}),
    ("gather-ratio-consumption", {"finished_width_cm": "50", "gather_ratio": "0.5"}),
    (
        "ease-allowance-check",
        {"body_cm": "100", "garment_cm": "104", "min_ease_cm": "6", "max_ease_cm": "2"},
    ),
    ("waistband-stretch-fit", {"waist_cm": "80", "band_rest_cm": "82", "stretch_bp": "3000"}),
    (
        "placket-overlap-plan",
        {"placket_length_cm": "60", "overlap_cm": "3", "buttons": "1", "button_diameter_mm": "15"},
    ),
    (
        "grade-rule-stack",
        {"base_cm": "88", "grade_increment_cm": "4", "sizes": "6", "size_step": "6"},
    ),
]


@calc_cases(PATTERN_CASES, group="production")
def test_pattern_exact_outcomes() -> None:
    """Pattern case table above carries the exact assertions."""


@calc_refusals(PATTERN_REFUSALS)
def test_pattern_refusals() -> None:
    """Pattern refusal table above carries the typed codes."""
