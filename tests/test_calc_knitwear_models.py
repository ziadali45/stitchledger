"""Exact outcomes for flatbed knitwear arithmetic calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_tables

CASES = calc_tables(
    (
        "knit-gauge-needles",
        ("gauge_per_inch", "bed_width_inch"),
        [
            (
                ("14", "52"),
                {"needle_count": "728", "pitch_mm": "1.814", "verdict": "knit_fine_gauge"},
            )
        ],
    ),
    (
        "knit-loop-length",
        ("yarn_m", "courses", "wales"),
        [
            (
                ("120", "400", "300"),
                {"loop_length_mm": "1.000", "total_loops": "120000", "verdict": "loop_tight"},
            )
        ],
    ),
    (
        "knit-course-density",
        ("courses", "length_cm"),
        [
            (
                ("560", "70"),
                {"courses_per_cm": "8.00", "row_height_mm": "1.250", "verdict": "knit_open_rows"},
            )
        ],
    ),
    (
        "knit-wale-density",
        ("wales", "width_cm"),
        [
            (
                ("420", "60"),
                {"wales_per_cm": "7.00", "wale_spacing_mm": "1.429", "verdict": "knit_open_wales"},
            )
        ],
    ),
    (
        "knit-panel-set-weight",
        ("panel_area_m2", "fabric_gsm", "panels"),
        [
            (
                ("0.45", "320", "4"),
                {"panel_weight_g": "144.0", "set_weight_g": "576.0", "verdict": "knit_light_panel"},
            )
        ],
    ),
    (
        "knit-yarn-order",
        ("garments", "yarn_g_per_garment", "waste_bp"),
        [
            (
                ("2000", "280", "400"),
                {"net_yarn_kg": "560.00", "gross_yarn_kg": "582.40", "verdict": "yarn_order_large"},
            )
        ],
    ),
    (
        "knit-machine-hours",
        ("courses", "courses_per_minute", "garments"),
        [
            (
                ("900", "30", "500"),
                {
                    "minutes_per_garment": "30.0",
                    "machine_hours": "250.00",
                    "verdict": "knit_capacity_tight",
                },
            )
        ],
    ),
    (
        "knit-rib-recovery-share",
        ("stretched_cm", "recovered_cm", "original_cm"),
        [
            (
                ("30", "21.5", "20"),
                {"recovery_pct": "85.00", "growth_cm": "1.5", "verdict": "rib_recovered"},
            )
        ],
    ),
    (
        "knit-intarsia-ends",
        ("colour_blocks", "ends_per_block", "garments"),
        [
            (
                ("18", "2", "300"),
                {"ends_per_garment": "36", "total_ends": "10800", "verdict": "intarsia_simple"},
            )
        ],
    ),
    (
        "knit-jacquard-float",
        ("float_wales", "wale_spacing_mm"),
        [
            (
                ("9", "1.6"),
                {"float_length_mm": "14.4", "float_wales": "9", "verdict": "float_snag_risk"},
            )
        ],
    ),
    (
        "knit-cable-cross",
        ("cross_wales", "cable_width_cm"),
        [
            (
                ("12", "3.2"),
                {"cross_wales_per_cm": "3.75", "cable_width_cm": "3.2", "verdict": "cable_raised"},
            )
        ],
    ),
    (
        "knit-shrink-relax",
        ("knitted_length_cm", "relaxed_length_cm"),
        [
            (
                ("80", "74"),
                {"length_change_cm": "-6.0", "relaxation_pct": "-7.50", "verdict": "relax_shrinks"},
            )
        ],
    ),
    (
        "knit-linking-rate",
        ("links", "minutes_per_link", "operators"),
        [
            (
                ("6000", "0.4", "6"),
                {
                    "total_linking_minutes": "2400.00",
                    "hours_per_operator": "6.67",
                    "verdict": "linking_flowing",
                },
            )
        ],
    ),
    (
        "knit-steam-set",
        ("steam_seconds", "garment_kg", "steam_kg_per_hour"),
        [
            (
                ("45", "0.35", "60"),
                {
                    "steam_per_garment_kg": "0.750",
                    "steam_per_kg": "2.143",
                    "verdict": "steam_heavy",
                },
            )
        ],
    ),
    (
        "knit-pilling-grade",
        ("pills", "area_cm2", "grade_limit_per_cm2"),
        [
            (
                ("140", "100", "1"),
                {"pills_per_cm2": "1.400", "pill_count": "140", "verdict": "pilling_fail"},
            )
        ],
    ),
    (
        "knit-needle-breakage",
        ("broken_needles", "courses", "needles"),
        [
            (
                ("6", "4000", "728"),
                {
                    "breaks_per_1000_courses": "1.500",
                    "bed_share_pct": "0.82",
                    "verdict": "needle_wear_normal",
                },
            )
        ],
    ),
)


@calc_cases(CASES, group="production")
def test_knitwear_models_exact_outcomes() -> None:
    """Case table above carries the exact assertions."""


REFUSALS = [
    ("knit-gauge-needles", {"gauge_per_inch": "0", "bed_width_inch": "52"}),
    ("knit-loop-length", {"yarn_m": "0", "courses": "400", "wales": "300"}),
    ("knit-course-density", {"courses": "0", "length_cm": "70"}),
    ("knit-wale-density", {"wales": "0", "width_cm": "60"}),
    ("knit-panel-set-weight", {"panel_area_m2": "0", "fabric_gsm": "320", "panels": "4"}),
    ("knit-yarn-order", {"garments": "0", "yarn_g_per_garment": "280", "waste_bp": "400"}),
    ("knit-machine-hours", {"courses": "0", "courses_per_minute": "30", "garments": "500"}),
    ("knit-rib-recovery-share", {"stretched_cm": "0", "recovered_cm": "21.5", "original_cm": "20"}),
    ("knit-intarsia-ends", {"colour_blocks": "0", "ends_per_block": "2", "garments": "300"}),
    ("knit-jacquard-float", {"float_wales": "0", "wale_spacing_mm": "1.6"}),
    ("knit-cable-cross", {"cross_wales": "0", "cable_width_cm": "3.2"}),
    ("knit-shrink-relax", {"knitted_length_cm": "0", "relaxed_length_cm": "74"}),
    ("knit-linking-rate", {"links": "0", "minutes_per_link": "0.4", "operators": "6"}),
    ("knit-steam-set", {"steam_seconds": "0", "garment_kg": "0.35", "steam_kg_per_hour": "60"}),
    ("knit-pilling-grade", {"pills": "140", "area_cm2": "0", "grade_limit_per_cm2": "1"}),
    ("knit-needle-breakage", {"broken_needles": "6", "courses": "0", "needles": "728"}),
]


@calc_refusals(REFUSALS)
def test_knitwear_models_refusals() -> None:
    """Zero on a positive parameter refuses with a typed code."""
