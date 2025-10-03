"""Exact outcomes for sublimation transfer arithmetic calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_tables

CASES = calc_tables(
    (
        "sublimation-transfer-yield",
        ("paper_area_m2", "garment_area_m2"),
        [
            (
                ("0.65", "0.55"),
                {
                    "paper_yield_pct": "84.62",
                    "waste_area_m2": "0.100",
                    "verdict": "paper_efficient",
                },
            )
        ],
    ),
    (
        "sublimation-press-energy",
        ("press_kw", "press_seconds", "garments"),
        [
            (
                ("3.2", "45", "600"),
                {"kwh_per_garment": "0.040", "batch_kwh": "24.00", "verdict": "press_energy_high"},
            )
        ],
    ),
    (
        "sublimation-ink-load",
        ("ink_g_per_m2", "print_area_m2"),
        [
            (
                ("9", "0.55"),
                {"ink_grams": "4.950", "ink_g_per_m2": "9.0", "verdict": "ink_load_light"},
            )
        ],
    ),
    (
        "sublimation-colour-shift",
        ("target_density", "achieved_density"),
        [
            (
                ("1.35", "1.31"),
                {
                    "density_share_pct": "97.04",
                    "density_gap": "-0.040",
                    "verdict": "colour_on_target",
                },
            )
        ],
    ),
    (
        "sublimation-polyester-share",
        ("polyester_bp", "minimum_bp"),
        [
            (
                ("8500", "6500"),
                {
                    "polyester_margin_points": "20.00",
                    "polyester_pct": "85.00",
                    "verdict": "polyester_suitable",
                },
            )
        ],
    ),
    (
        "sublimation-ghosting-risk",
        ("paper_shift_mm", "print_width_cm"),
        [
            (
                ("0.6", "32"),
                {"shift_share_pct": "0.188", "shift_mm": "0.6", "verdict": "ghosting_unlikely"},
            )
        ],
    ),
    (
        "sublimation-press-pressure",
        ("force_n", "platen_area_m2"),
        [
            (
                ("9000", "0.24"),
                {"pressure_kpa": "37.5", "force_n": "9000.0", "verdict": "pressure_firm"},
            )
        ],
    ),
    (
        "sublimation-dwell-window",
        ("dwell_seconds", "fabric_thickness_mm"),
        [
            (
                ("45", "0.8"),
                {"seconds_per_mm": "56.2", "dwell_seconds": "45.0", "verdict": "dwell_short"},
            )
        ],
    ),
    (
        "sublimation-paper-cost",
        ("paper_cents_per_m2", "area_m2", "garments"),
        [
            (
                ("210", "0.65", "600"),
                {
                    "paper_cents_per_garment": "136",
                    "batch_paper_cents": "81900",
                    "verdict": "paper_cost_high",
                },
            )
        ],
    ),
    (
        "sublimation-shrink-press",
        ("before_cm", "after_cm"),
        [
            (
                ("70", "68.4"),
                {
                    "press_shrink_pct": "2.29",
                    "length_lost_cm": "1.6",
                    "verdict": "press_shrink_low",
                },
            )
        ],
    ),
    (
        "sublimation-registration",
        ("offset_mm", "tolerance_mm"),
        [
            (
                ("0.8", "1.5"),
                {
                    "offset_margin_mm": "0.700",
                    "tolerance_used_pct": "53.33",
                    "verdict": "registration_pass",
                },
            )
        ],
    ),
    (
        "sublimation-batch-rate",
        ("presses", "cycle_seconds", "shift_hours"),
        [
            (
                ("3", "70", "7.5"),
                {
                    "garments_per_shift": "1157",
                    "garments_per_press": "386",
                    "verdict": "sublimation_capacity_low",
                },
            )
        ],
    ),
    (
        "sublimation-ink-penetration",
        ("penetration_um", "fibre_diameter_um"),
        [
            (
                ("42", "18"),
                {
                    "penetration_ratio": "2.333",
                    "penetration_um": "42.0",
                    "verdict": "penetration_deep",
                },
            )
        ],
    ),
    (
        "sublimation-wash-retention",
        ("initial_density", "washed_density"),
        [
            (
                ("1.35", "1.28"),
                {
                    "retained_density_pct": "94.81",
                    "density_loss": "0.070",
                    "verdict": "sublimation_fast",
                },
            )
        ],
    ),
    (
        "sublimation-edge-bleed",
        ("bleed_mm", "line_width_mm"),
        [
            (
                ("0.18", "1.5"),
                {"bleed_share_pct": "12.00", "bleed_mm": "0.180", "verdict": "bleed_sharp"},
            )
        ],
    ),
    (
        "sublimation-temperature-margin",
        ("press_temp_c", "scorch_temp_c"),
        [
            (
                ("205", "235"),
                {"temperature_margin_c": "30.0", "press_temp_c": "205.0", "verdict": "scorch_safe"},
            )
        ],
    ),
)


@calc_cases(CASES, group="production")
def test_sublimation_models_exact_outcomes() -> None:
    """Case table above carries the exact assertions."""


REFUSALS = [
    ("sublimation-transfer-yield", {"paper_area_m2": "0", "garment_area_m2": "0.55"}),
    ("sublimation-press-energy", {"press_kw": "0", "press_seconds": "45", "garments": "600"}),
    ("sublimation-ink-load", {"ink_g_per_m2": "0", "print_area_m2": "0.55"}),
    ("sublimation-colour-shift", {"target_density": "0", "achieved_density": "1.31"}),
    ("sublimation-ghosting-risk", {"paper_shift_mm": "0", "print_width_cm": "32"}),
    ("sublimation-press-pressure", {"force_n": "0", "platen_area_m2": "0.24"}),
    ("sublimation-dwell-window", {"dwell_seconds": "0", "fabric_thickness_mm": "0.8"}),
    ("sublimation-paper-cost", {"paper_cents_per_m2": "0", "area_m2": "0.65", "garments": "600"}),
    ("sublimation-shrink-press", {"before_cm": "0", "after_cm": "68.4"}),
    ("sublimation-registration", {"offset_mm": "0", "tolerance_mm": "1.5"}),
    ("sublimation-batch-rate", {"presses": "0", "cycle_seconds": "70", "shift_hours": "7.5"}),
    ("sublimation-ink-penetration", {"penetration_um": "0", "fibre_diameter_um": "18"}),
    ("sublimation-wash-retention", {"initial_density": "0", "washed_density": "1.28"}),
    ("sublimation-edge-bleed", {"bleed_mm": "0", "line_width_mm": "1.5"}),
    ("sublimation-temperature-margin", {"press_temp_c": "0", "scorch_temp_c": "235"}),
]


@calc_refusals(REFUSALS)
def test_sublimation_models_refusals() -> None:
    """Zero on a positive parameter refuses with a typed code."""
