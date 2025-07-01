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
