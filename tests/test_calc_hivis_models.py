"""Exact outcomes for high-visibility workwear arithmetic calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_tables

CASES = calc_tables(
    (
        "hivis-background-area",
        ("garment_area_m2", "fluorescent_area_m2"),
        [
            (
                ("1.4", "0.85"),
                {
                    "background_share_pct": "60.71",
                    "fluorescent_area_m2": "0.850",
                    "verdict": "hivis_class_area",
                },
            )
        ],
    ),
    (
        "hivis-tape-length",
        ("tape_bands", "torso_circumference_m", "sleeve_bands", "sleeve_circumference_m"),
        [
            (
                ("2", "1.15", "2", "0.42"),
                {"tape_length_m": "3.140", "torso_tape_m": "2.300", "verdict": "tape_standard"},
            )
        ],
    ),
    (
        "hivis-tape-area",
        ("tape_length_m", "tape_width_mm"),
        [
            (
                ("4.2", "50"),
                {"tape_area_m2": "0.210", "tape_width_mm": "50.0", "verdict": "tape_area_class3"},
            )
        ],
    ),
    (
        "hivis-luminance-factor",
        ("measured_luminance", "reference_luminance"),
        [
            (
                ("72", "92"),
                {
                    "luminance_factor": "0.783",
                    "luminance_pct": "78.26",
                    "verdict": "luminance_bright",
                },
            )
        ],
    ),
    (
        "hivis-retro-coefficient",
        ("intensity_cd", "lux", "illuminance_area_m2"),
        [
            (
                ("45", "2.5", "0.05"),
                {"retro_coefficient": "360.0", "intensity_cd": "45.0", "verdict": "retro_bright"},
            )
        ],
    ),
    (
        "hivis-wash-durability",
        ("initial_coefficient", "washed_coefficient", "cycles"),
        [
            (
                ("420", "360", "25"),
                {"retained_pct": "85.71", "loss_per_cycle_pct": "0.571", "verdict": "tape_durable"},
            )
        ],
    ),
    (
        "hivis-band-spacing",
        ("torso_length_cm", "bands", "band_width_cm"),
        [
            (
                ("70", "2", "5"),
                {"band_gap_cm": "20.0", "covered_length_cm": "10.0", "verdict": "bands_spread"},
            )
        ],
    ),
    (
        "hivis-contrast-trim",
        ("trim_area_m2", "garment_area_m2"),
        [
            (
                ("0.25", "1.4"),
                {"trim_share_pct": "17.86", "trim_area_m2": "0.250", "verdict": "trim_minor"},
            )
        ],
    ),
    (
        "hivis-uv-exposure",
        ("uv_hours", "fade_bp_per_100h"),
        [(("300", "400"), {"fade_pct": "12.00", "retained_pct": "88.00", "verdict": "uv_stable"})],
    ),
    (
        "hivis-tape-seam-strength",
        ("seam_force_n", "tape_width_mm"),
        [
            (
                ("180", "50"),
                {
                    "strength_n_per_mm": "3.600",
                    "seam_force_n": "180.0",
                    "verdict": "tape_seam_strong",
                },
            )
        ],
    ),
    (
        "hivis-segmented-tape",
        ("segment_mm", "gap_mm", "tape_length_m"),
        [
            (
                ("20", "5", "4.2"),
                {
                    "coverage_pct": "80.00",
                    "reflective_length_m": "3.360",
                    "verdict": "segment_dense",
                },
            )
        ],
    ),
    (
        "hivis-flame-tape",
        ("exposure_seconds", "char_length_mm", "limit_mm"),
        [
            (
                ("12", "85", "100"),
                {
                    "char_margin_mm": "15.0",
                    "char_rate_mm_per_s": "7.083",
                    "verdict": "flame_tape_pass",
                },
            )
        ],
    ),
    (
        "hivis-rain-visibility",
        ("dry_coefficient", "wet_coefficient"),
        [
            (
                ("420", "340"),
                {
                    "wet_retained_pct": "80.95",
                    "wet_coefficient": "340.0",
                    "verdict": "rain_visible",
                },
            )
        ],
    ),
    (
        "hivis-garment-class",
        ("background_m2", "tape_m2"),
        [
            (
                ("0.85", "0.21"),
                {
                    "combined_visible_m2": "1.060",
                    "tape_share_pct": "19.81",
                    "verdict": "class_three_area",
                },
            )
        ],
    ),
    (
        "hivis-tape-cost",
        ("tape_length_m", "tape_cents_per_m", "garments"),
        [
            (
                ("4.2", "85", "500"),
                {
                    "tape_cents_per_garment": "357",
                    "batch_tape_cents": "178500",
                    "verdict": "tape_cost_high",
                },
            )
        ],
    ),
    (
        "hivis-inspection-interval",
        ("wear_hours_per_week", "inspection_hours_limit"),
        [
            (
                ("38", "500"),
                {
                    "weeks_between_inspections": "13.2",
                    "inspections_per_year": "3.95",
                    "verdict": "inspection_frequent",
                },
            )
        ],
    ),
)


@calc_cases(CASES, group="quality")
def test_hivis_models_exact_outcomes() -> None:
    """Case table above carries the exact assertions."""


REFUSALS = [
    ("hivis-background-area", {"garment_area_m2": "0", "fluorescent_area_m2": "0.85"}),
    (
        "hivis-tape-length",
        {
            "tape_bands": "0",
            "torso_circumference_m": "1.15",
            "sleeve_bands": "2",
            "sleeve_circumference_m": "0.42",
        },
    ),
    ("hivis-tape-area", {"tape_length_m": "0", "tape_width_mm": "50"}),
    ("hivis-luminance-factor", {"measured_luminance": "0", "reference_luminance": "92"}),
    ("hivis-retro-coefficient", {"intensity_cd": "0", "lux": "2.5", "illuminance_area_m2": "0.05"}),
    (
        "hivis-wash-durability",
        {"initial_coefficient": "0", "washed_coefficient": "360", "cycles": "25"},
    ),
    ("hivis-band-spacing", {"torso_length_cm": "0", "bands": "2", "band_width_cm": "5"}),
    ("hivis-contrast-trim", {"trim_area_m2": "0", "garment_area_m2": "1.4"}),
    ("hivis-uv-exposure", {"uv_hours": "0", "fade_bp_per_100h": "400"}),
    ("hivis-tape-seam-strength", {"seam_force_n": "0", "tape_width_mm": "50"}),
    ("hivis-segmented-tape", {"segment_mm": "0", "gap_mm": "5", "tape_length_m": "4.2"}),
    ("hivis-flame-tape", {"exposure_seconds": "0", "char_length_mm": "85", "limit_mm": "100"}),
    ("hivis-rain-visibility", {"dry_coefficient": "0", "wet_coefficient": "340"}),
    ("hivis-garment-class", {"background_m2": "0", "tape_m2": "0.21"}),
    ("hivis-tape-cost", {"tape_length_m": "0", "tape_cents_per_m": "85", "garments": "500"}),
    ("hivis-inspection-interval", {"wear_hours_per_week": "0", "inspection_hours_limit": "500"}),
]


@calc_refusals(REFUSALS)
def test_hivis_models_refusals() -> None:
    """Zero on a positive parameter refuses with a typed code."""
