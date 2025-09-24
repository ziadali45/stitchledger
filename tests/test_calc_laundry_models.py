"""Exact outcomes for garment laundry calculators.

Pins derive from the stated bases: load against rated dry capacity,
dose on weight of fabric with bath concentration beside it, pumice
net of reuse, dryer loads in whole rounds, moisture on dry weight,
and bleach dilution as exact proportion.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

LAUNDRY_CASES = [
    (
        "wash-load-ratio",
        {"garment_kg": "180", "machine_capacity_kg": "200", "liquor_ratio": "8"},
        {
            "load_pct": "90.00",
            "bath_litres": "1440.0",
            "headroom_kg": "20.0",
            "verdict": "load_optimal",
        },
    ),
    (
        "wash-load-ratio",
        {"garment_kg": "240", "machine_capacity_kg": "200", "liquor_ratio": "8"},
        {"load_pct": "120.00", "headroom_kg": "-40.0", "verdict": "overloaded"},
    ),
    (
        "wash-load-ratio",
        {"garment_kg": "80", "machine_capacity_kg": "200", "liquor_ratio": "8"},
        {"load_pct": "40.00", "verdict": "underloaded"},
    ),
    (
        "enzyme-dose-plan",
        {
            "garment_kg": "180",
            "dose_pct_owf": "1.5",
            "bath_litres": "1440",
            "enzyme_cost_cents_per_kg": "2400",
        },
        {
            "enzyme_kg": "2.700",
            "concentration_g_per_litre": "1.88",
            "liquor_ratio": "8.00",
            "enzyme_cost_cents": 6480,
            "verdict": "enzyme_dosed",
        },
    ),
    (
        "stone-wash-pumice",
        {
            "garments": "1000",
            "pumice_kg_per_garment": "0.8",
            "reuse_cycles": "4",
            "pumice_cost_cents_per_kg": "120",
        },
        {
            "gross_pumice_kg": "800.0",
            "net_pumice_kg": "200.0",
            "net_kg_per_garment": "0.200",
            "pumice_cost_cents": 24000,
            "verdict": "pumice_costed",
        },
    ),
    (
        "dryer-capacity-plan",
        {"wet_kg": "900", "dryer_capacity_kg": "150", "cycle_minutes": "45", "dryers": "2"},
        {
            "loads": 6,
            "rounds": 3,
            "minutes_needed": "135.0",
            "shift_capacity_kg": "3200.0",
            "utilisation_pct": "28.12",
            "verdict": "capacity_sufficient",
        },
    ),
    (
        "dryer-capacity-plan",
        {"wet_kg": "3600", "dryer_capacity_kg": "150", "cycle_minutes": "45", "dryers": "2"},
        {
            "loads": 24,
            "rounds": 12,
            "minutes_needed": "540.0",
            "utilisation_pct": "112.50",
            "verdict": "capacity_shortfall",
        },
    ),
    (
        "hydro-extractor-moisture",
        {"wet_kg": "260", "dry_kg": "180"},
        {
            "moisture_pct": "44.44",
            "water_held_kg": "80.0",
            "water_to_remove_kg": "0.0",
            "weight_at_target_kg": "288.0",
            "verdict": "extraction_sufficient",
        },
    ),
    (
        "hydro-extractor-moisture",
        {"wet_kg": "320", "dry_kg": "180"},
        {"moisture_pct": "77.78", "water_to_remove_kg": "32.0", "verdict": "extraction_shortfall"},
    ),
    (
        "softener-dose-cost",
        {
            "garment_kg": "180",
            "dose_ml_per_kg": "12",
            "bath_litres": "1440",
            "softener_cost_cents_per_litre": "650",
        },
        {
            "softener_ml": "2160.0",
            "softener_litres": "2.160",
            "concentration_ml_per_litre": "1.50",
            "softener_cost_cents": 1404,
            "verdict": "softener_dosed",
        },
    ),
    (
        "bleach-strength-dilution",
        {"stock_strength_bp": "1200", "target_strength_bp": "150", "bath_litres": "1440"},
        {
            "stock_litres": "180.00",
            "water_litres": "1260.00",
            "dilution_ratio": "8.00",
            "stock_share_pct": "12.50",
            "verdict": "dilution_planned",
        },
    ),
    (
        "denim-stone-wash-load",
        {"garments": "400", "garment_weight_kg": "0.8", "machine_capacity_kg": "100"},
        {"total_kg": "320.0", "batches": 4, "kg_per_batch": "80.0", "load_pct": "80.00"},
    ),
    (
        "denim-stone-wash-load",
        {"garments": "90", "garment_weight_kg": "0.8", "machine_capacity_kg": "100"},
        {"batches": 1, "load_pct": "72.00", "verdict": "wash_planned"},
    ),
    (
        "denim-enzyme-dose",
        {"fabric_kg": "320", "dose_g_per_kg": "2", "enzyme_rate_cents_per_kg": "9.00"},
        {"enzyme_grams": "640.0", "enzyme_cost_cents": 576, "cents_per_kg_fabric": "1.80"},
    ),
    (
        "denim-enzyme-dose",
        {"fabric_kg": "3200", "dose_g_per_kg": "2", "enzyme_rate_cents_per_kg": "90.00"},
        {"enzyme_cost_cents": 57600, "verdict": "enzyme_dear"},
    ),
    (
        "denim-bleach-neutraliser",
        {"bleach_litres": "40", "neutraliser_g_per_litre": "25"},
        {"neutraliser_grams": "1000.0", "neutraliser_kg": "1.000", "verdict": "quench_standard"},
    ),
    (
        "denim-bleach-neutraliser",
        {"bleach_litres": "300", "neutraliser_g_per_litre": "25"},
        {"neutraliser_kg": "7.500", "verdict": "quench_large"},
    ),
    (
        "denim-shrinkage-grade",
        {"before_cm": "100", "after_cm": "97", "tolerance_bp": "400"},
        {"shrinkage_pct": "3.00", "lost_cm": "3.00", "verdict": "shrinkage_within"},
    ),
    (
        "denim-shrinkage-grade",
        {"before_cm": "100", "after_cm": "94", "tolerance_bp": "400"},
        {"shrinkage_pct": "6.00", "verdict": "shrinkage_beyond_tolerance"},
    ),
    (
        "denim-whisker-time",
        {"garments": "400", "minutes_each": "3", "operators": "5"},
        {"total_minutes": "1200.0", "elapsed_hours": "4.00", "verdict": "dry_process_held"},
    ),
    (
        "denim-whisker-time",
        {"garments": "2000", "minutes_each": "3", "operators": "5"},
        {"elapsed_hours": "20.00", "verdict": "dry_process_gate"},
    ),
    (
        "denim-water-per-garment",
        {"bath_litres": "2000", "rinses": "3", "garments": "400"},
        {"total_litres": "8000.0", "litres_per_garment": "20.0", "fills": 4},
    ),
    (
        "denim-water-per-garment",
        {"bath_litres": "3000", "rinses": "5", "garments": "200"},
        {"litres_per_garment": "90.0", "verdict": "water_heavy"},
    ),
    (
        "denim-pumice-reuse",
        {"pumice_kg": "100", "loss_bp": "1000", "cycles": "5"},
        {"remaining_kg": "59.0", "retained_pct": "59.05", "verdict": "pumice_serviceable"},
    ),
    (
        "denim-pumice-reuse",
        {"pumice_kg": "100", "loss_bp": "2000", "cycles": "5"},
        {"remaining_kg": "32.8", "verdict": "pumice_spent"},
    ),
    (
        "denim-colour-loss",
        {"initial_lightness": "22", "after_lightness": "31", "target_delta": "8"},
        {"lightness_delta": "9.00", "fade_share_pct": "112.50", "verdict": "fade_beyond_target"},
    ),
    (
        "denim-colour-loss",
        {"initial_lightness": "22", "after_lightness": "28", "target_delta": "8"},
        {"lightness_delta": "6.00", "verdict": "fade_within_target"},
    ),
]


@calc_cases(LAUNDRY_CASES, group="production")
def test_laundry_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


LAUNDRY_REFUSALS = [
    ("denim-shrinkage-grade", {"before_cm": "100", "after_cm": "101", "tolerance_bp": "400"}),
    (
        "denim-colour-loss",
        {"initial_lightness": "30", "after_lightness": "28", "target_delta": "8"},
    ),
    ("wash-load-ratio", {"garment_kg": "0", "machine_capacity_kg": "200", "liquor_ratio": "8"}),
    ("hydro-extractor-moisture", {"wet_kg": "150", "dry_kg": "180"}),
    (
        "bleach-strength-dilution",
        {"stock_strength_bp": "1200", "target_strength_bp": "1200", "bath_litres": "1440"},
    ),
]


@calc_refusals(LAUNDRY_REFUSALS)
def test_laundry_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""
