"""Exact outcomes for pattern-room calculators.

Hand-derived: intake 96-72=24 over 4 darts is 6.00 each (split);
pleats 60 + 2*3*6=96 of a 150 width is 64.00%; gathers 50*2.5+3=128
cut width; ease 104-100=4 inside a 2..6 band is 4.00% of body.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

PATTERN_CASES = (
    calc_table(
        "dart-intake-distribution",
        ("hip_cm", "waist_cm", "darts"),
        [
            (
                ("96", "72", "4"),
                {"intake_cm": "24.00", "per_dart_cm": "6.00", "verdict": "split_darts"},
            ),
            (
                ("92", "76", "4"),
                {"per_dart_cm": "4.00", "dart_point_allowance_cm": "2.00", "verdict": "balanced"},
            ),
        ],
    )
    + calc_table(
        "pleat-fabric-allowance",
        ("finished_width_cm", "pleats", "pleat_depth_cm", "fabric_width_cm"),
        [
            (
                ("60", "6", "3", "150"),
                {"consumed_width_cm": "96.00", "fold_cloth_cm": "36.00", "width_use_pct": "64.00"},
            ),
            (("90", "10", "4", "150"), {"consumed_width_cm": "170.00", "verdict": "exceeds_width"}),
        ],
    )
    + calc_table(
        "gather-ratio-consumption",
        ("finished_width_cm", "gather_ratio", "panels", "seam_allowance_cm"),
        [
            (
                ("50", "2.5", "2", None),
                {"cut_width_cm": "128.00", "total_cut_cm": "256.00", "verdict": "full_gather"},
            ),
            (
                ("40", "1.5", None, "1"),
                {"cut_width_cm": "62.00", "fullness_cloth_cm": "20.00", "verdict": "soft_gather"},
            ),
        ],
    )
    + calc_table(
        "ease-allowance-check",
        ("body_cm", "garment_cm", "min_ease_cm", "max_ease_cm"),
        [
            (
                ("100", "104", "2", "6"),
                {"ease_cm": "4.00", "ease_pct_of_body": "4.00", "band_width_cm": "4.00"},
            ),
            (("100", "101", "2", "6"), {"ease_cm": "1.00", "verdict": "tight"}),
            (("100", "108", "2", "6"), {"ease_cm": "8.00", "verdict": "oversized"}),
        ],
    )
    + calc_table(
        "sleeve-cap-ease",
        ("armhole_cm", "sleeve_cap_cm"),
        [
            (
                ("48", "51"),
                {"cap_ease_cm": "3.00", "ease_over_target_cm": "0.50", "verdict": "set_in"},
            ),
            (("48", "47"), {"cap_ease_cm": "-1.00", "verdict": "cap_short"}),
        ],
    )
    + calc_table(
        "collar-roll-allowance",
        ("neck_cm", "collar_stand_cm", "collar_fall_cm"),
        [
            (
                ("40", "3", "4.5"),
                {
                    "cut_length_cm": "48.00",
                    "roll_allowance_cm": "6.00",
                    "verdict": "fall_covers_stand",
                },
            )
        ],
    )
    + calc_table(
        "waistband-stretch-fit",
        ("waist_cm", "band_rest_cm", "stretch_bp"),
        [
            (
                ("80", "64", "3000"),
                {"working_stretch_pct": "25.00", "negative_ease_cm": "16.00", "verdict": "grips"},
            ),
            (("80", "50", "3000"), {"working_stretch_pct": "60.00", "verdict": "overstretched"}),
        ],
    )
    + calc_table(
        "hem-allowance-cost",
        ("hem_circumference_cm", "hem_depth_cm", "garments", "fabric_price_per_m"),
        [
            (
                ("200", "5", "100", "3.00"),
                {"hem_cloth_m2_per_garment": "0.2000", "hem_cost_cents_per_garment": 60},
            )
        ],
    )
    + calc_table(
        "pocket-bag-consumption",
        ("pocket_width_cm", "pocket_depth_cm", "pockets"),
        [
            (
                ("16", "20", "2"),
                {"cut_area_cm2_per_pocket": "792.00", "garment_pocketing_m2": "0.1584"},
            )
        ],
    )
    + calc_table(
        "placket-overlap-plan",
        ("placket_length_cm", "overlap_cm", "buttons", "button_diameter_mm"),
        [
            (
                ("60", "3", "7", "15"),
                {"button_spacing_cm": "10.00", "cover_margin_mm": "15.00", "verdict": "covered"},
            ),
            (("60", "1.5", "7", "15"), {"cover_margin_mm": "0.00", "verdict": "gapes"}),
        ],
    )
    + calc_table(
        "notch-spacing-plan",
        ("seam_length_cm", "notches"),
        [
            (("90", "8"), {"notch_spacing_cm": "10.00", "segments": 9, "verdict": "guided"}),
            (("40", "8"), {"notch_spacing_cm": "4.44", "verdict": "crowded"}),
        ],
    )
    + calc_table(
        "grade-rule-stack",
        ("base_cm", "grade_increment_cm", "sizes", "size_step"),
        [
            (
                ("88", "4", "6", "2"),
                {"graded_cm": "96.00", "largest_cm": "108.00", "total_spread_cm": "20.00"},
            ),
            (("88", "4", "6", "5"), {"graded_cm": "108.00", "verdict": "extreme_size"}),
        ],
    )
)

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


LINGERIE_CASES = (
    calc_table(
        "bra-cup-difference",
        ("bust_cm", "underbust_cm"),
        [
            (("95", "80"), {"difference_cm": "15.0", "cup_steps": 6, "verdict": "cup_full"}),
            (("90", "80"), {"cup_steps": 4, "verdict": "cup_standard"}),
        ],
    )
    + calc_table(
        "bra-band-stretch",
        ("band_length_cm", "underbust_cm", "stretch_bp"),
        [
            (("70", "80", "2000"), {"stretched_cm": "84.0", "verdict": "band_fits"}),
            (("70", "80", "1000"), {"stretched_cm": "77.0", "verdict": "band_tight"}),
        ],
    )
    + calc_table(
        "bra-strap-pressure",
        ("strap_width_mm", "load_n"),
        [
            (("15", "6"), {"pressure_n_per_mm": "0.400", "verdict": "strap_comfortable"}),
            (("10", "8"), {"pressure_n_per_mm": "0.800", "verdict": "strap_digs"}),
        ],
    )
    + calc_table(
        "underwire-fit",
        ("wire_length_cm", "cup_width_cm"),
        [
            (("27", "14"), {"length_ratio": "1.929", "verdict": "wire_encases"}),
            (("22", "14"), {"length_ratio": "1.571", "verdict": "wire_short"}),
        ],
    )
    + calc_table(
        "lace-panel-consumption",
        ("lace_width_cm", "panel_width_cm", "repeats"),
        [
            (("9", "40", "4"), {"used_cm": "36.0", "verdict": "lace_fits"}),
            (("9", "40", "5"), {"margin_cm": "-5.0", "verdict": "lace_overflows"}),
        ],
    )
    + calc_table(
        "brief-elastic-tension",
        ("elastic_length_cm", "waist_cm", "recovery_bp"),
        [
            (
                ("60", "72", "3000"),
                {"extended_cm": "78.0", "extension_pct": "20.00", "verdict": "elastic_holds"},
            ),
            (("60", "72", "1000"), {"extended_cm": "66.0", "verdict": "elastic_slips"}),
        ],
    )
    + calc_table(
        "hook-eye-adjustment",
        ("hook_rows", "adjustment_cm"),
        [
            (("3", "2"), {"range_cm": "4.0", "verdict": "adjustment_wide"}),
            (("3", "1.5"), {"range_cm": "3.0", "verdict": "adjustment_standard"}),
        ],
    )
    + calc_table(
        "moulded-cup-depth",
        ("mould_depth_cm", "cup_depth_cm"),
        [
            (("9.2", "9"), {"depth_margin_cm": "0.20", "verdict": "mould_matches"}),
            (("10", "9"), {"depth_margin_cm": "1.00", "verdict": "mould_off"}),
        ],
    )
)


@calc_cases(LINGERIE_CASES, group="production")
def test_lingerie_exact_outcomes() -> None:
    """Lingerie case table above carries the exact assertions."""


MATERNITY_CASES = (
    calc_table(
        "maternity-waistband-stretch",
        ("bump_circumference_cm", "waistband_cm", "stretch_bp"),
        [
            (("110", "80", "5000"), {"capacity_cm": "120.0", "verdict": "waistband_accommodates"}),
            (("110", "80", "2500"), {"capacity_cm": "100.0", "verdict": "waistband_tight"}),
        ],
    )
    + calc_table(
        "maternity-panel-growth",
        ("panel_length_cm", "growth_allowance_cm"),
        [
            (
                ("70", "14"),
                {
                    "extended_length_cm": "84.0",
                    "growth_share_pct": "20.00",
                    "verdict": "growth_covered",
                },
            ),
            (("70", "7"), {"growth_share_pct": "10.00", "verdict": "growth_short"}),
        ],
    )
    + calc_table(
        "nursing-access-opening",
        ("opening_cm", "required_opening_cm"),
        [
            (("18", "15"), {"margin_cm": "3.0", "verdict": "access_held"}),
            (("12", "15"), {"margin_cm": "-3.0", "verdict": "access_tight"}),
        ],
    )
    + calc_table(
        "maternity-support-band",
        ("support_band_cm", "bust_cm"),
        [
            (("6", "100"), {"band_share_pct": "6.00", "verdict": "support_wide"}),
            (("3", "100"), {"band_share_pct": "3.00", "verdict": "support_narrow"}),
        ],
    )
    + calc_table(
        "adaptive-magnetic-closure",
        ("magnet_count", "closure_force_n", "required_force_n"),
        [
            (("6", "3", "15"), {"total_force_n": "18.0", "verdict": "closure_secure"}),
            (("4", "3", "15"), {"total_force_n": "12.0", "verdict": "closure_weak"}),
        ],
    )
    + calc_table(
        "adaptive-seated-fit",
        ("seated_waist_cm", "standing_waist_cm"),
        [
            (("88", "82"), {"expansion_pct": "7.32", "verdict": "seated_ease_needed"}),
            (("83", "82"), {"expansion_cm": "1.0", "verdict": "seated_ease_standard"}),
        ],
    )
    + calc_table(
        "adaptive-back-opening",
        ("back_opening_cm", "garment_length_cm"),
        [
            (("60", "90"), {"opening_share_pct": "66.67", "verdict": "opening_full"}),
            (("40", "90"), {"opening_share_pct": "44.44", "verdict": "opening_partial"}),
        ],
    )
    + calc_table(
        "tactile-label-size",
        ("label_height_mm", "required_height_mm"),
        [
            (("12", "10"), {"margin_mm": "2.00", "verdict": "label_legible"}),
            (("8", "10"), {"margin_mm": "-2.00", "verdict": "label_small"}),
        ],
    )
)


@calc_cases(MATERNITY_CASES, group="production")
def test_maternity_adaptive_exact_outcomes() -> None:
    """Maternity and adaptive case table above carries the exact assertions."""


PLUS_SIZE_CASES = (
    calc_table(
        "plus-size-bust-grading",
        ("base_bust_cm", "grade_step_cm", "sizes"),
        [
            (("110", "6", "6"), {"largest_bust_cm": "140.0", "verdict": "grade_wide"}),
            (("110", "5", "4"), {"range_cm": "15.0", "verdict": "grade_standard"}),
        ],
    )
    + calc_table(
        "plus-size-armhole",
        ("armhole_depth_cm", "bust_cm"),
        [
            (("32", "120"), {"armhole_share_pct": "26.67", "verdict": "armhole_deep"}),
            (("26", "120"), {"armhole_share_pct": "21.67", "verdict": "armhole_standard"}),
        ],
    )
    + calc_table(
        "plus-size-dart-distribution",
        ("dart_intake_cm", "waist_hip_difference_cm"),
        [
            (("12", "25"), {"dart_share_pct": "48.00", "verdict": "dart_balanced"}),
            (("18", "25"), {"dart_share_pct": "72.00", "verdict": "dart_heavy"}),
        ],
    )
    + calc_table(
        "plus-size-rise-proportion",
        ("rise_cm", "inseam_cm"),
        [
            (("32", "76"), {"rise_share_pct": "42.11", "verdict": "rise_high"}),
            (("24", "76"), {"rise_share_pct": "31.58", "verdict": "rise_standard"}),
        ],
    )
    + calc_table(
        "plus-size-neckline",
        ("neck_width_cm", "shoulder_cm"),
        [
            (("16", "44"), {"neck_share_pct": "36.36", "verdict": "neck_wide"}),
            (("14", "44"), {"neck_share_pct": "31.82", "verdict": "neck_standard"}),
        ],
    )
    + calc_table(
        "plus-size-sleeve-ease",
        ("sleeve_bicep_cm", "arm_circumference_cm", "ease_cm"),
        [
            (("48", "42", "5"), {"actual_ease_cm": "6.0", "verdict": "sleeve_ease_held"}),
            (("45", "42", "5"), {"actual_ease_cm": "3.0", "verdict": "sleeve_tight"}),
        ],
    )
    + calc_table(
        "plus-size-hem-sweep",
        ("hem_sweep_cm", "hip_cm"),
        [
            (("150", "130"), {"flare_pct": "15.38", "verdict": "hem_flared"}),
            (("128", "130"), {"flare_cm": "-2.0", "verdict": "hem_straight"}),
        ],
    )
    + calc_table(
        "plus-size-panel-layout",
        ("fabric_width_cm", "panel_width_cm", "panels"),
        [
            (("150", "70", "2"), {"waste_cm": "10.0", "verdict": "layout_fits"}),
            (("150", "80", "2"), {"used_cm": "160.0", "verdict": "layout_overflows"}),
        ],
    )
)


@calc_cases(PLUS_SIZE_CASES, group="production")
def test_plus_size_exact_outcomes() -> None:
    """Plus-size case table above carries the exact assertions."""
