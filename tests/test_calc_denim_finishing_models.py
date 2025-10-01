"""Exact outcomes for denim finishing arithmetic calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_tables

CASES = calc_tables(
    (
        "denim-stone-ratio",
        ("stone_kg", "garment_kg"),
        [
            (
                ("80", "100"),
                {
                    "stone_ratio": "0.800",
                    "stone_per_garment_kg": "0.800",
                    "verdict": "stone_balanced",
                },
            )
        ],
    ),
    (
        "denim-cellulase-dose",
        ("dose_g_per_litre", "bath_litres", "garment_kg"),
        [
            (
                ("2", "800", "100"),
                {
                    "enzyme_total_g": "1600.00",
                    "enzyme_g_per_kg": "16.00",
                    "verdict": "enzyme_strong",
                },
            )
        ],
    ),
    (
        "denim-ozone-fade",
        ("ozone_minutes", "fade_per_minute_bp", "target_fade_bp"),
        [
            (
                ("20", "150", "2500"),
                {"achieved_fade_bp": "3000", "minutes_needed": "16.7", "verdict": "ozone_reached"},
            )
        ],
    ),
    (
        "denim-whisker-depth",
        ("whisker_mm", "thigh_width_cm"),
        [
            (
                ("12", "28"),
                {"whisker_share_pct": "4.29", "whisker_mm": "12.0", "verdict": "whisker_soft"},
            )
        ],
    ),
    (
        "denim-laser-power",
        ("power_w", "speed_mm_per_second", "passes"),
        [
            (
                ("120", "400", "2"),
                {"energy_j_per_mm": "0.600", "energy_per_pass": "0.300", "verdict": "laser_safe"},
            )
        ],
    ),
    (
        "denim-spray-pp-dose",
        ("solution_ml", "garments", "concentration_bp"),
        [
            (
                ("5000", "100", "300"),
                {
                    "solution_ml_per_garment": "50.0",
                    "active_ml_per_garment": "1.500",
                    "verdict": "pp_standard",
                },
            )
        ],
    ),
    (
        "denim-back-coating",
        ("coating_gsm", "fabric_gsm", "add_on_bp"),
        [
            (
                ("20", "340", "600"),
                {"added_gsm": "20.4", "total_gsm": "360.4", "verdict": "coating_heavy"},
            )
        ],
    ),
    (
        "denim-rinse-water",
        ("rinse_litres", "garment_kg", "rinses"),
        [
            (
                ("600", "100", "3"),
                {
                    "total_rinse_litres": "1800.00",
                    "litres_per_kg": "18.00",
                    "verdict": "rinse_lean",
                },
            )
        ],
    ),
    (
        "denim-tint-uptake",
        ("dye_g", "fabric_kg", "exhaustion_bp"),
        [
            (
                ("800", "100", "7500"),
                {"dye_on_fabric_g": "600.00", "dye_g_per_kg": "6.00", "verdict": "tint_deep"},
            )
        ],
    ),
    (
        "denim-abrasion-loss",
        ("initial_gsm", "final_gsm"),
        [
            (
                ("360", "335"),
                {"mass_loss_gsm": "25.0", "mass_loss_pct": "6.94", "verdict": "abrasion_mild"},
            )
        ],
    ),
    (
        "denim-crease-retention",
        ("pressed_angle_deg", "recovered_angle_deg"),
        [
            (
                ("30", "27"),
                {"retention_pct": "90.00", "angle_lost_deg": "-3.0", "verdict": "crease_held"},
            )
        ],
    ),
    (
        "denim-shrink-compensation",
        ("target_length_cm", "shrinkage_bp"),
        [
            (
                ("100", "600"),
                {"cut_length_cm": "106.4", "allowance_cm": "6.4", "verdict": "shrinkage_standard"},
            )
        ],
    ),
    (
        "denim-hem-twist",
        ("twist_cm", "inseam_cm"),
        [
            (
                ("2.4", "80"),
                {"twist_share_pct": "3.00", "twist_cm": "2.4", "verdict": "twist_accepted"},
            )
        ],
    ),
    (
        "denim-pocket-stain",
        ("stain_area_cm2", "pocket_area_cm2"),
        [
            (
                ("6", "120"),
                {"stain_coverage_pct": "5.00", "clean_area_cm2": "114.0", "verdict": "stain_clean"},
            )
        ],
    ),
    (
        "denim-dryer-load",
        ("wet_kg", "dryer_capacity_kg", "cycle_minutes"),
        [
            (
                ("85", "100", "45"),
                {"load_share_pct": "85.00", "kg_per_hour": "113.3", "verdict": "dryer_balanced"},
            )
        ],
    ),
    (
        "denim-manual-scrape-rate",
        ("garments", "scrape_minutes_per_garment", "operators"),
        [
            (
                ("400", "3", "4"),
                {
                    "total_scrape_minutes": "1200.00",
                    "garments_per_operator_hour": "20.00",
                    "verdict": "scrape_flowing",
                },
            )
        ],
    ),
)


@calc_cases(CASES, group="production")
def test_denim_finishing_models_exact_outcomes() -> None:
    """Case table above carries the exact assertions."""


REFUSALS = [
    ("denim-stone-ratio", {"stone_kg": "0", "garment_kg": "100"}),
    ("denim-cellulase-dose", {"dose_g_per_litre": "0", "bath_litres": "800", "garment_kg": "100"}),
    (
        "denim-ozone-fade",
        {"ozone_minutes": "0", "fade_per_minute_bp": "150", "target_fade_bp": "2500"},
    ),
    ("denim-whisker-depth", {"whisker_mm": "0", "thigh_width_cm": "28"}),
    ("denim-laser-power", {"power_w": "0", "speed_mm_per_second": "400", "passes": "2"}),
    ("denim-spray-pp-dose", {"solution_ml": "0", "garments": "100", "concentration_bp": "300"}),
    ("denim-back-coating", {"coating_gsm": "0", "fabric_gsm": "340", "add_on_bp": "600"}),
    ("denim-rinse-water", {"rinse_litres": "0", "garment_kg": "100", "rinses": "3"}),
    ("denim-tint-uptake", {"dye_g": "0", "fabric_kg": "100", "exhaustion_bp": "7500"}),
    ("denim-abrasion-loss", {"initial_gsm": "0", "final_gsm": "335"}),
    ("denim-crease-retention", {"pressed_angle_deg": "0", "recovered_angle_deg": "27"}),
    ("denim-shrink-compensation", {"target_length_cm": "0", "shrinkage_bp": "600"}),
    ("denim-hem-twist", {"twist_cm": "2.4", "inseam_cm": "0"}),
    ("denim-pocket-stain", {"stain_area_cm2": "0", "pocket_area_cm2": "120"}),
    ("denim-dryer-load", {"wet_kg": "0", "dryer_capacity_kg": "100", "cycle_minutes": "45"}),
    (
        "denim-manual-scrape-rate",
        {"garments": "0", "scrape_minutes_per_garment": "3", "operators": "4"},
    ),
]


@calc_refusals(REFUSALS)
def test_denim_finishing_models_refusals() -> None:
    """Zero on a positive parameter refuses with a typed code."""
