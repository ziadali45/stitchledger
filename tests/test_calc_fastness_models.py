"""Exact outcomes for fastness and durability calculators.

Hand-derived: grade 4.5 over a 4 minimum is a 0.50 margin; light
loss 0.5 per 100 h over 200 h leaves grade 4.00 from 5; elastic
stretched 15, recovered 10.5 from 10 original recovers 90.00%.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

FASTNESS_CASES = [
    (
        "wash-fastness-margin",
        {"grade": "4.5", "min_grade": "4", "washes": "5"},
        {"grade_margin": "0.50", "half_steps_over_minimum": 1, "verdict": "fastness_pass"},
    ),
    (
        "wash-fastness-margin",
        {"grade": "3.5", "min_grade": "4", "washes": "5"},
        {"grade_margin": "-0.50", "verdict": "fastness_fail"},
    ),
    (
        "perspiration-fastness-margin",
        {"acid_grade": "4.5", "alkaline_grade": "3.5", "min_grade": "4"},
        {"worst_grade": "3.50", "grade_spread": "1.00", "verdict": "perspiration_fail"},
    ),
    (
        "light-fastness-exposure",
        {"exposure_hours": "200", "grade_loss_per_100h": "0.5", "min_grade": "4"},
        {"remaining_grade": "4.00", "hours_to_minimum": "200", "verdict": "colour_holds"},
    ),
    (
        "light-fastness-exposure",
        {"exposure_hours": "300", "grade_loss_per_100h": "0.5", "min_grade": "4"},
        {"remaining_grade": "3.50", "verdict": "faded_below_minimum"},
    ),
    (
        "zipper-cycle-life",
        {"cycles_tested": "750", "required_cycles": "500", "failures": "0"},
        {"cycle_margin": "250", "life_multiple": "1.5000", "verdict": "zipper_durable"},
    ),
    (
        "zipper-cycle-life",
        {"cycles_tested": "750", "required_cycles": "500", "failures": "1"},
        {"verdict": "zipper_short_lived"},
    ),
    (
        "elastic-recovery-cycles",
        {"stretched_cm": "15", "recovered_cm": "10.5", "original_cm": "10", "cycles": "100"},
        {"recovery_pct": "90.00", "permanent_growth_cm": "0.50", "verdict": "elastic_recovers"},
    ),
    (
        "dimensional-stability-cycles",
        {"before_cm": "100", "after_cm": "97", "washes": "3"},
        {"change_pct": "-3.00", "change_cm": "-3.00", "verdict": "stable"},
    ),
    (
        "dimensional-stability-cycles",
        {"before_cm": "100", "after_cm": "95", "washes": "3"},
        {"change_pct": "-5.00", "verdict": "shrunk"},
    ),
    (
        "skew-bow-percent",
        {"skew_cm": "3", "width_cm": "150", "bow_cm": "1.5"},
        {"skew_pct": "2.00", "bow_pct": "1.00", "worst_pct": "2.00", "verdict": "grain_straight"},
    ),
    (
        "skew-bow-percent",
        {"skew_cm": "6", "width_cm": "150", "bow_cm": "1.5"},
        {"skew_pct": "4.00", "verdict": "skew_bow_fail"},
    ),
    (
        "bursting-strength-ball",
        {"burst_pressure_kpa": "450", "required_kpa": "400", "specimen_area_cm2": "50"},
        {"pressure_margin_kpa": "50.00", "margin_pct": "12.50", "burst_force_n": "2250.00"},
    ),
    (
        "abrasion-endpoint-margin",
        {"cycles_to_endpoint": "30000", "required_cycles": "20000", "mass_loss_bp": "250"},
        {"cycle_margin": "10000", "life_multiple": "1.5000", "mass_loss_pct": "2.50"},
    ),
    (
        "pilling-box-cycles",
        {"pilling_grade": "4", "min_grade": "3.5", "box_cycles": "5000"},
        {"grade_margin": "0.50", "verdict": "surface_clean"},
    ),
    (
        "snagging-resistance",
        {"snags_per_100cm2": "2", "max_snags_per_100cm2": "5"},
        {"snag_margin_per_100cm2": "3.00", "density_share_of_max_pct": "40.00"},
    ),
    (
        "snagging-resistance",
        {"snags_per_100cm2": "7", "max_snags_per_100cm2": "5"},
        {"snag_margin_per_100cm2": "-2.00", "verdict": "snags"},
    ),
    (
        "button-impact-margin",
        {"impact_energy_j": "0.8", "required_energy_j": "0.6", "buttons": "6"},
        {"energy_margin_j": "0.2000", "margin_pct": "33.33", "verdict": "button_survives"},
    ),
]

FASTNESS_REFUSALS = [
    ("wash-fastness-margin", {"grade": "5.5", "min_grade": "4", "washes": "5"}),
    (
        "elastic-recovery-cycles",
        {"stretched_cm": "10", "recovered_cm": "10", "original_cm": "10", "cycles": "10"},
    ),
    ("pilling-box-cycles", {"pilling_grade": "5.5", "min_grade": "3.5", "box_cycles": "5000"}),
]


@calc_cases(FASTNESS_CASES, group="quality")
def test_fastness_exact_outcomes() -> None:
    """Fastness case table above carries the exact assertions."""


@calc_refusals(FASTNESS_REFUSALS)
def test_fastness_refusals() -> None:
    """Fastness refusal table above carries the typed codes."""


RAIN_CASES = (
    calc_table(
        "rain-spray-rating",
        ("spray_rating", "required_rating", "washes"),
        [
            (("90", "80", "5"), {"rating_margin": 10, "verdict": "spray_held"}),
            (("70", "80", "5"), {"rating_margin": -10, "verdict": "spray_wet_out"}),
        ],
    )
    + calc_table(
        "rain-head-retention",
        ("head_before_mm", "head_after_mm"),
        [
            (("15000", "13000"), {"retained_pct": "86.67", "verdict": "head_retained"}),
            (("15000", "9000"), {"retained_pct": "60.00", "verdict": "head_degraded"}),
        ],
    )
    + calc_table(
        "rain-seam-leak",
        ("seam_leak_minutes", "required_minutes", "pressure_mm"),
        [
            (("30", "20", "1000"), {"margin_minutes": 10, "verdict": "seam_sealed"}),
            (("10", "20", "1000"), {"margin_minutes": -10, "verdict": "seam_leaks"}),
        ],
    )
    + calc_table(
        "dwr-repellency-decay",
        ("dwr_grade", "initial_grade"),
        [
            (("4", "5"), {"grade_loss": 1, "verdict": "dwr_held"}),
            (("2", "5"), {"grade_loss": 3, "verdict": "dwr_decayed"}),
        ],
    )
    + calc_table(
        "rain-membrane-breathability",
        ("membrane_mvtr", "required_mvtr"),
        [
            (("15000", "10000"), {"ratio": "1.500", "verdict": "membrane_breathes"}),
            (("8000", "10000"), {"surplus": -2000, "verdict": "membrane_clammy"}),
        ],
    )
    + calc_table(
        "rain-hood-coverage",
        ("hood_brim_cm", "face_width_cm"),
        [
            (("9", "16"), {"coverage_ratio": "0.562", "verdict": "hood_sheds"}),
            (("6", "16"), {"coverage_ratio": "0.375", "verdict": "hood_short"}),
        ],
    )
    + calc_table(
        "rain-cuff-seal",
        ("cuff_circumference_cm", "wrist_circumference_cm"),
        [
            (("20", "18"), {"ease_cm": "2.0", "verdict": "cuff_sealed"}),
            (("24", "18"), {"ease_cm": "6.0", "verdict": "cuff_open"}),
        ],
    )
    + calc_table(
        "rain-weight-gain",
        ("garment_weight_g", "rain_uptake_g"),
        [
            (("400", "30"), {"gain_pct": "7.50", "verdict": "shell_sheds"}),
            (("400", "80"), {"gain_pct": "20.00", "verdict": "shell_soaks"}),
        ],
    )
)


@calc_cases(RAIN_CASES, group="quality")
def test_rainwear_exact_outcomes() -> None:
    """Rainwear case table above carries the exact assertions."""
