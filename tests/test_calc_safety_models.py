"""Exact outcomes for safety-model calculators: workwear protection."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_table

WORKWEAR_CASES = (
    calc_table(
        "hivis-reflective-coverage",
        ("reflective_area_m2", "background_area_m2", "required_reflective_m2"),
        [
            (
                ("0.13", "0.8", "0.13"),
                {"reflective_share_pct": "13.98", "verdict": "hivis_covered"},
            ),
            (("0.10", "0.8", "0.13"), {"reflective_margin_m2": "-0.03", "verdict": "hivis_short"}),
        ],
    )
    + calc_table(
        "arc-flash-margin",
        ("arc_rating_cal_cm2", "incident_energy_cal_cm2"),
        [
            (
                ("8", "6.5"),
                {"margin_cal_cm2": "1.5", "headroom_pct": "23.08", "verdict": "arc_protected"},
            ),
            (("4", "6.5"), {"margin_cal_cm2": "-2.5", "verdict": "arc_underrated"}),
        ],
    )
    + calc_table(
        "flame-char-assessment",
        ("char_length_mm", "limit_mm", "afterflame_seconds"),
        [
            (("80", "100", "1"), {"char_margin_mm": "20.0", "verdict": "flame_held"}),
            (("120", "100", "1"), {"char_margin_mm": "-20.0", "verdict": "flame_failed"}),
            (("80", "100", "5"), {"verdict": "flame_failed"}),
        ],
    )
    + calc_table(
        "abrasion-endurance",
        ("abrasion_cycles", "required_cycles", "mass_loss_mg"),
        [
            (
                ("20000", "15000", "40"),
                {
                    "cycle_margin": 5000,
                    "loss_per_1000_cycles_mg": "2.00",
                    "verdict": "abrasion_held",
                },
            ),
            (("10000", "15000", "40"), {"cycle_margin": -5000, "verdict": "abrasion_worn"}),
        ],
    )
    + calc_table(
        "tear-strength-margin",
        ("tear_force_n", "required_force_n", "specimen_width_mm"),
        [
            (
                ("45", "30", "50"),
                {"margin_n": "15.0", "force_per_mm": "0.90", "verdict": "tear_held"},
            ),
            (("25", "30", "50"), {"margin_n": "-5.0", "verdict": "tear_weak"}),
        ],
    )
    + calc_table(
        "chemical-breakthrough",
        ("breakthrough_minutes", "required_minutes", "permeation_rate"),
        [
            (("480", "240", "0.5"), {"margin_minutes": 240, "verdict": "chemical_held"}),
            (("120", "240", "0.5"), {"margin_minutes": -120, "verdict": "chemical_breached"}),
        ],
    )
    + calc_table(
        "cut-resistance-level",
        ("cut_force_n", "level_threshold_n"),
        [
            (("22", "15"), {"level_ratio": "1.467", "verdict": "cut_level_held"}),
            (("10", "15"), {"level_ratio": "0.667", "verdict": "cut_level_short"}),
        ],
    )
    + calc_table(
        "antistatic-resistivity",
        ("resistivity_log10_ohm", "limit_log10_ohm"),
        [
            (("8", "9"), {"decades_below_limit": "1.00", "verdict": "antistatic_held"}),
            (("11", "9"), {"decades_below_limit": "-2.00", "verdict": "antistatic_failed"}),
        ],
    )
)


@calc_cases(WORKWEAR_CASES, group="quality")
def test_workwear_exact_outcomes() -> None:
    """Workwear case table above carries the exact assertions."""


GLOVE_CASES = (
    calc_table(
        "glove-cut-resistance",
        ("cut_force_n", "required_force_n"),
        [
            (("22", "15"), {"level_ratio": "1.467", "verdict": "glove_cut_held"}),
            (("10", "15"), {"margin_n": "-5.0", "verdict": "glove_cut_short"}),
        ],
    )
    + calc_table(
        "glove-dexterity",
        ("dexterity_pin_mm", "required_pin_mm"),
        [
            (("6.5", "8"), {"margin_mm": "1.50", "verdict": "dexterity_held"}),
            (("11", "8"), {"margin_mm": "-3.00", "verdict": "dexterity_clumsy"}),
        ],
    )
    + calc_table(
        "glove-wet-grip",
        ("grip_force_n", "dry_force_n"),
        [
            (("35", "50"), {"retained_pct": "70.00", "verdict": "grip_retained"}),
            (("25", "50"), {"retained_pct": "50.00", "verdict": "grip_slips_wet"}),
        ],
    )
    + calc_table(
        "glove-cuff-coverage",
        ("cuff_length_cm", "wrist_to_elbow_cm"),
        [
            (("15", "28"), {"coverage_pct": "53.57", "verdict": "cuff_gauntlet"}),
            (("8", "28"), {"coverage_pct": "28.57", "verdict": "cuff_wrist"}),
        ],
    )
    + calc_table(
        "footwear-toe-cap",
        ("toe_cap_force_kn", "required_kn"),
        [
            (("20", "15"), {"margin_kn": "5.0", "verdict": "toe_cap_held"}),
            (("12", "15"), {"margin_kn": "-3.0", "verdict": "toe_cap_weak"}),
        ],
    )
    + calc_table(
        "footwear-puncture-resistance",
        ("sole_thickness_mm", "puncture_force_n", "required_force_n"),
        [
            (("6", "1400", "1100"), {"force_per_mm": "233.3", "verdict": "puncture_held"}),
            (("6", "900", "1100"), {"margin_n": "-200.0", "verdict": "puncture_risk"}),
        ],
    )
    + calc_table(
        "footwear-slip-resistance",
        ("slip_coefficient", "required_coefficient"),
        [
            (("0.45", "0.36"), {"margin": "0.090", "verdict": "slip_held"}),
            (("0.3", "0.36"), {"margin": "-0.060", "verdict": "slip_risk"}),
        ],
    )
    + calc_table(
        "footwear-ankle-support",
        ("boot_height_cm", "ankle_height_cm"),
        [
            (("18", "12"), {"margin_cm": "6.0", "verdict": "ankle_supported"}),
            (("10", "12"), {"margin_cm": "-2.0", "verdict": "ankle_exposed"}),
        ],
    )
)


@calc_cases(GLOVE_CASES, group="quality")
def test_glove_footwear_exact_outcomes() -> None:
    """Glove and footwear case table above carries the exact assertions."""


MARTIAL_CASES = (
    calc_table(
        "martial-gi-weight",
        ("gi_weight_gsm", "required_gsm"),
        [
            (("550", "450"), {"margin_gsm": 100, "verdict": "gi_competition"}),
            (("350", "450"), {"margin_gsm": -100, "verdict": "gi_training"}),
        ],
    )
    + calc_table(
        "martial-belt-length",
        ("belt_length_cm", "waist_cm", "wraps"),
        [
            (("300", "86", "2"), {"tail_cm": "64.0", "verdict": "belt_tails_long"}),
            (("220", "86", "2"), {"tail_cm": "24.0", "verdict": "belt_tails_short"}),
        ],
    )
    + calc_table(
        "martial-glove-weight",
        ("glove_weight_oz", "required_oz"),
        [
            (("16", "14"), {"margin_oz": "2.0", "verdict": "glove_class_held"}),
            (("12", "14"), {"margin_oz": "-2.0", "verdict": "glove_light"}),
        ],
    )
    + calc_table(
        "martial-shin-guard",
        ("shin_guard_length_cm", "shin_cm"),
        [
            (("40", "38"), {"coverage_pct": "105.26", "verdict": "shin_covered"}),
            (("32", "38"), {"coverage_pct": "84.21", "verdict": "shin_exposed"}),
        ],
    )
    + calc_table(
        "martial-mouthguard",
        ("mouthguard_thickness_mm", "required_mm"),
        [
            (("4", "3"), {"margin_mm": "1.00", "verdict": "mouthguard_held"}),
            (("2", "3"), {"margin_mm": "-1.00", "verdict": "mouthguard_thin"}),
        ],
    )
    + calc_table(
        "martial-headguard",
        ("headguard_coverage_bp", "required_bp"),
        [
            (("8500", "8000"), {"margin_bp": 500, "verdict": "headguard_held"}),
            (("7000", "8000"), {"margin_bp": -1000, "verdict": "headguard_gap"}),
        ],
    )
    + calc_table(
        "martial-trouser-stretch",
        ("trouser_stretch_bp", "required_bp"),
        [
            (("4000", "3000"), {"margin_bp": 1000, "verdict": "kick_free"}),
            (("2000", "3000"), {"margin_bp": -1000, "verdict": "kick_restricted"}),
        ],
    )
    + calc_table(
        "martial-rashguard",
        ("rashguard_compression_bp", "required_bp"),
        [
            (("2500", "2000"), {"margin_bp": 500, "verdict": "rashguard_held"}),
            (("1500", "2000"), {"margin_bp": -500, "verdict": "rashguard_loose"}),
        ],
    )
)


@calc_cases(MARTIAL_CASES, group="quality")
def test_martial_exact_outcomes() -> None:
    """Martial arts case table above carries the exact assertions."""


HUNTING_CASES = (
    calc_table(
        "hunting-blaze-orange",
        ("blaze_orange_bp", "required_bp"),
        [
            (("6000", "5000"), {"margin_bp": 1000, "verdict": "visible_held"}),
            (("4000", "5000"), {"margin_bp": -1000, "verdict": "visible_low"}),
        ],
    )
    + calc_table(
        "hunting-camo-scale",
        ("camo_pattern_scale_cm", "distance_m"),
        [
            (("15", "100"), {"scale_per_metre": "0.150", "verdict": "camo_macro"}),
            (("5", "100"), {"scale_per_metre": "0.050", "verdict": "camo_micro"}),
        ],
    )
    + calc_table(
        "hunting-boot-insulation",
        ("boot_insulation_gsm", "temperature_c"),
        [(("600", "-10"), {"verdict": "boots_warm"}), (("200", "-10"), {"verdict": "boots_cold"})],
    )
    + calc_table(
        "hunting-shell-pockets",
        ("jacket_pocket_count", "shells"),
        [
            (("4", "25"), {"shells_per_pocket": "6.25", "verdict": "shells_carried"}),
            (("2", "25"), {"shells_per_pocket": "12.50", "verdict": "shells_short"}),
        ],
    )
    + calc_table(
        "hunting-scent-control",
        ("scent_control_bp", "required_bp"),
        [
            (("9000", "8000"), {"margin_bp": 1000, "verdict": "scent_held"}),
            (("7000", "8000"), {"margin_bp": -1000, "verdict": "scent_detectable"}),
        ],
    )
    + calc_table(
        "hunting-trigger-glove",
        ("glove_trigger_finger_mm", "required_mm"),
        [
            (("2", "3"), {"margin_mm": "1.00", "verdict": "trigger_feel_held"}),
            (("5", "3"), {"margin_mm": "-2.00", "verdict": "trigger_numb"}),
        ],
    )
    + calc_table(
        "hunting-pack-load",
        ("pack_volume_litres", "load_kg"),
        [
            (("45", "12"), {"kg_per_litre": "0.267", "verdict": "pack_standard"}),
            (("45", "20"), {"kg_per_litre": "0.444", "verdict": "pack_heavy"}),
        ],
    )
    + calc_table(
        "hunting-quiet-fabric",
        ("quiet_fabric_db", "limit_db"),
        [
            (("35", "40"), {"margin_db": "5.0", "verdict": "fabric_quiet"}),
            (("48", "40"), {"margin_db": "-8.0", "verdict": "fabric_noisy"}),
        ],
    )
)


@calc_cases(HUNTING_CASES, group="quality")
def test_hunting_exact_outcomes() -> None:
    """Hunting case table above carries the exact assertions."""


BOXING_CASES = (
    calc_table(
        "boxing-glove-weight",
        ("glove_weight_oz", "required_oz"),
        [
            (("16", "14"), {"margin_oz": "2.0", "verdict": "glove_class_held"}),
            (("12", "14"), {"margin_oz": "-2.0", "verdict": "glove_light"}),
        ],
    )
    + calc_table(
        "boxing-hand-wrap",
        ("hand_wrap_length_m", "hand_circumference_cm"),
        [
            (("4.5", "20"), {"wraps": "22.5", "verdict": "wrap_ample"}),
            (("2.5", "20"), {"wraps": "12.5", "verdict": "wrap_short"}),
        ],
    )
    + calc_table(
        "boxing-headguard",
        ("headguard_coverage_bp", "required_bp"),
        [
            (("8500", "8000"), {"margin_bp": 500, "verdict": "headguard_held"}),
            (("7000", "8000"), {"margin_bp": -1000, "verdict": "headguard_gap"}),
        ],
    )
    + calc_table(
        "boxing-mouthguard",
        ("mouthguard_thickness_mm", "required_mm"),
        [
            (("4", "3"), {"margin_mm": "1.00", "verdict": "mouthguard_held"}),
            (("2", "3"), {"margin_mm": "-1.00", "verdict": "mouthguard_thin"}),
        ],
    )
    + calc_table(
        "boxing-shorts-length",
        ("shorts_length_cm", "thigh_cm"),
        [
            (("42", "40"), {"shorts_share_pct": "105.00", "verdict": "shorts_classic"}),
            (("34", "40"), {"shorts_share_pct": "85.00", "verdict": "shorts_short"}),
        ],
    )
    + calc_table(
        "boxing-boot-height",
        ("boot_height_cm", "ankle_cm"),
        [
            (("18", "12"), {"margin_cm": "6.0", "verdict": "ankle_supported"}),
            (("10", "12"), {"margin_cm": "-2.0", "verdict": "ankle_exposed"}),
        ],
    )
    + calc_table(
        "boxing-robe-length",
        ("robe_length_cm", "torso_cm"),
        [
            (("105", "62"), {"robe_share_pct": "169.35", "verdict": "robe_long"}),
            (("80", "62"), {"robe_share_pct": "129.03", "verdict": "robe_short"}),
        ],
    )
    + calc_table(
        "boxing-groin-guard",
        ("groin_guard_coverage_bp", "required_bp"),
        [
            (("9500", "9000"), {"margin_bp": 500, "verdict": "guard_held"}),
            (("8000", "9000"), {"margin_bp": -1000, "verdict": "guard_gap"}),
        ],
    )
)


@calc_cases(BOXING_CASES, group="quality")
def test_boxing_exact_outcomes() -> None:
    """Boxing case table above carries the exact assertions."""


CRICKET_CASES = (
    calc_table(
        "cricket-helmet-grille",
        ("helmet_grille_gap_mm", "ball_diameter_mm"),
        [
            (("40", "72"), {"gap_share_pct": "55.56", "verdict": "ball_excluded"}),
            (("80", "72"), {"gap_share_pct": "111.11", "verdict": "ball_enters"}),
        ],
    )
    + calc_table(
        "cricket-pad-length",
        ("pad_length_cm", "shin_cm"),
        [
            (("55", "42"), {"coverage_pct": "130.95", "verdict": "shin_covered"}),
            (("38", "42"), {"coverage_pct": "90.48", "verdict": "shin_exposed"}),
        ],
    )
    + calc_table(
        "cricket-glove-padding",
        ("glove_padding_mm", "required_mm"),
        [
            (("18", "15"), {"margin_mm": "3.00", "verdict": "padding_held"}),
            (("12", "15"), {"margin_mm": "-3.00", "verdict": "padding_thin"}),
        ],
    )
    + calc_table(
        "cricket-abdominal-guard",
        ("box_coverage_bp", "required_bp"),
        [
            (("9500", "9000"), {"margin_bp": 500, "verdict": "guard_held"}),
            (("8500", "9000"), {"margin_bp": -500, "verdict": "guard_gap"}),
        ],
    )
    + calc_table(
        "cricket-thigh-pad",
        ("thigh_pad_coverage_bp", "required_bp"),
        [
            (("8000", "7500"), {"margin_bp": 500, "verdict": "thigh_covered"}),
            (("7000", "7500"), {"margin_bp": -500, "verdict": "thigh_exposed"}),
        ],
    )
    + calc_table(
        "cricket-spike-density",
        ("spike_count", "sole_area_cm2"),
        [
            (("11", "150"), {"spikes_per_100cm2": "7.33", "verdict": "traction_held"}),
            (("7", "150"), {"spikes_per_100cm2": "4.67", "verdict": "traction_sparse"}),
        ],
    )
    + calc_table(
        "cricket-sweater-weight",
        ("sweater_weight_g", "body_weight_kg"),
        [
            (("600", "80"), {"g_per_kg": "7.50", "verdict": "sweater_light"}),
            (("900", "80"), {"g_per_kg": "11.25", "verdict": "sweater_heavy"}),
        ],
    )
    + calc_table(
        "cricket-trouser-length",
        ("trouser_length_cm", "leg_cm"),
        [
            (("105", "100"), {"coverage_pct": "105.00", "verdict": "trouser_full"}),
            (("95", "100"), {"coverage_pct": "95.00", "verdict": "trouser_short"}),
        ],
    )
)


@calc_cases(CRICKET_CASES, group="quality")
def test_cricket_exact_outcomes() -> None:
    """Cricket case table above carries the exact assertions."""


HOCKEY_CASES = (
    calc_table(
        "hockey-shin-guard",
        ("shin_guard_length_cm", "shin_cm"),
        [
            (("42", "40"), {"coverage_pct": "105.00", "verdict": "shin_covered"}),
            (("38", "40"), {"coverage_pct": "95.00", "verdict": "shin_exposed"}),
        ],
    )
    + calc_table(
        "hockey-glove-padding",
        ("glove_padding_mm", "required_mm"),
        [
            (("12", "10"), {"margin_mm": "2.00", "verdict": "padding_held"}),
            (("8", "10"), {"margin_mm": "-2.00", "verdict": "padding_thin"}),
        ],
    )
    + calc_table(
        "hockey-mouthguard",
        ("mouthguard_thickness_mm", "required_mm"),
        [
            (("4", "3"), {"margin_mm": "1.00", "verdict": "mouthguard_held"}),
            (("2", "3"), {"margin_mm": "-1.00", "verdict": "mouthguard_thin"}),
        ],
    )
    + calc_table(
        "hockey-skirt-length",
        ("skirt_length_cm", "thigh_cm"),
        [
            (("36", "40"), {"skirt_share_pct": "90.00", "verdict": "skirt_classic"}),
            (("28", "40"), {"skirt_share_pct": "70.00", "verdict": "skirt_short"}),
        ],
    )
    + calc_table(
        "hockey-stud-density",
        ("shoe_stud_count", "sole_area_cm2"),
        [
            (("14", "150"), {"studs_per_100cm2": "9.33", "verdict": "traction_held"}),
            (("9", "150"), {"studs_per_100cm2": "6.00", "verdict": "traction_sparse"}),
        ],
    )
    + calc_table(
        "hockey-sock-height",
        ("sock_height_cm", "shin_cm"),
        [
            (("42", "40"), {"coverage_pct": "105.00", "verdict": "shin_covered"}),
            (("36", "40"), {"coverage_pct": "90.00", "verdict": "shin_exposed"}),
        ],
    )
    + calc_table(
        "hockey-face-mask",
        ("face_mask_gap_mm", "ball_diameter_mm"),
        [
            (("30", "73"), {"gap_share_pct": "41.10", "verdict": "ball_excluded"}),
            (("80", "73"), {"gap_share_pct": "109.59", "verdict": "ball_enters"}),
        ],
    )
    + calc_table(
        "hockey-kit-weight",
        ("kit_weight_g", "body_weight_kg"),
        [
            (("800", "75"), {"g_per_kg": "10.67", "verdict": "kit_light"}),
            (("1100", "75"), {"g_per_kg": "14.67", "verdict": "kit_heavy"}),
        ],
    )
)


@calc_cases(HOCKEY_CASES, group="quality")
def test_hockey_exact_outcomes() -> None:
    """Hockey case table above carries the exact assertions."""
