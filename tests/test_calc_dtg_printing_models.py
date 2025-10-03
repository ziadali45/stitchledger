"""Exact outcomes for direct-to-garment printing arithmetic calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_tables

CASES = calc_tables(
    (
        "dtg-ink-coverage",
        ("print_area_cm2", "ink_ml"),
        [
            (
                ("900", "18"),
                {"ink_ml_per_100cm2": "2.000", "ink_ml": "18.000", "verdict": "dtg_ink_lean"},
            )
        ],
    ),
    (
        "dtg-pretreat-dose",
        ("pretreat_ml", "garment_area_m2"),
        [
            (
                ("28", "0.5"),
                {"pretreat_ml_per_m2": "56.0", "pretreat_ml": "28.0", "verdict": "pretreat_dry"},
            )
        ],
    ),
    (
        "dtg-white-underbase",
        ("underbase_ml", "colour_ink_ml"),
        [
            (
                ("14", "9"),
                {
                    "total_ink_ml": "23.000",
                    "underbase_share_pct": "60.87",
                    "verdict": "underbase_heavy",
                },
            )
        ],
    ),
    (
        "dtg-cure-energy",
        ("cure_seconds", "heater_kw", "garments"),
        [
            (
                ("150", "9", "400"),
                {"kwh_per_garment": "0.375", "batch_kwh": "150.00", "verdict": "cure_energy_high"},
            )
        ],
    ),
    (
        "dtg-print-speed",
        ("print_height_cm", "carriage_cm_per_second", "passes"),
        [
            (
                ("40", "1.2", "2"),
                {"print_seconds": "66.7", "prints_per_hour": "54.0", "verdict": "dtg_fast_print"},
            )
        ],
    ),
    (
        "dtg-nozzle-health",
        ("total_nozzles", "blocked_nozzles"),
        [
            (
                ("3200", "40"),
                {"blocked_share_pct": "1.25", "working_nozzles": "3160", "verdict": "head_healthy"},
            )
        ],
    ),
    (
        "dtg-ink-cost",
        ("ink_ml", "ink_cents_per_litre"),
        [
            (
                ("23", "18000"),
                {"ink_cost_cents": "414", "ink_ml": "23.000", "verdict": "dtg_cost_high"},
            )
        ],
    ),
    (
        "dtg-resolution-dot",
        ("dpi", "dot_volume_pl"),
        [
            (
                ("1440", "12"),
                {"dot_pitch_um": "17.6", "dot_volume_pl": "12.0", "verdict": "dtg_fine_detail"},
            )
        ],
    ),
    (
        "dtg-garment-loading",
        ("load_seconds", "print_seconds", "unload_seconds"),
        [
            (
                ("18", "65", "12"),
                {
                    "cycle_seconds": "95.0",
                    "loading_share_pct": "18.95",
                    "verdict": "loading_balanced",
                },
            )
        ],
    ),
    (
        "dtg-wash-fastness",
        ("initial_density", "washed_density", "washes"),
        [
            (
                ("1.45", "1.32", "10"),
                {
                    "retained_density_pct": "91.03",
                    "loss_per_wash_pct": "0.897",
                    "verdict": "dtg_fade_slow",
                },
            )
        ],
    ),
    (
        "dtg-platen-size",
        ("print_width_cm", "platen_width_cm", "print_height_cm", "platen_height_cm"),
        [
            (
                ("32", "40", "42", "50"),
                {
                    "print_area_cm2": "1344.0",
                    "platen_share_pct": "67.20",
                    "verdict": "platen_roomy",
                },
            )
        ],
    ),
    (
        "dtg-humidity-window",
        ("room_humidity_bp", "target_bp"),
        [
            (
                ("5200", "4500"),
                {
                    "deviation_points": "7.00",
                    "room_humidity_pct": "52.00",
                    "verdict": "humidity_inside",
                },
            )
        ],
    ),
    (
        "dtg-ink-waste-flush",
        ("flush_ml", "prints", "ink_used_ml"),
        [
            (
                ("180", "400", "9200"),
                {"flush_share_pct": "1.96", "flush_ml_per_print": "0.450", "verdict": "flush_lean"},
            )
        ],
    ),
    (
        "dtg-colour-gamut",
        ("covered_colours", "palette_colours"),
        [
            (
                ("46", "50"),
                {"gamut_coverage_pct": "92.00", "outside_colours": "4", "verdict": "gamut_wide"},
            )
        ],
    ),
    (
        "dtg-pretreat-dry-time",
        ("wet_ml", "evaporation_ml_per_minute"),
        [(("28", "7"), {"dry_minutes": "4.0", "wet_ml": "28.0", "verdict": "pretreat_quick_dry"})],
    ),
    (
        "dtg-batch-throughput",
        ("printers", "prints_per_hour", "shift_hours"),
        [
            (
                ("4", "28", "7.5"),
                {
                    "prints_per_shift": "840",
                    "prints_per_printer": "210",
                    "verdict": "dtg_capacity_low",
                },
            )
        ],
    ),
)


@calc_cases(CASES, group="production")
def test_dtg_printing_models_exact_outcomes() -> None:
    """Case table above carries the exact assertions."""


REFUSALS = [
    ("dtg-ink-coverage", {"print_area_cm2": "0", "ink_ml": "18"}),
    ("dtg-pretreat-dose", {"pretreat_ml": "0", "garment_area_m2": "0.5"}),
    ("dtg-white-underbase", {"underbase_ml": "0", "colour_ink_ml": "9"}),
    ("dtg-cure-energy", {"cure_seconds": "0", "heater_kw": "9", "garments": "400"}),
    ("dtg-print-speed", {"print_height_cm": "0", "carriage_cm_per_second": "1.2", "passes": "2"}),
    ("dtg-nozzle-health", {"total_nozzles": "0", "blocked_nozzles": "40"}),
    ("dtg-ink-cost", {"ink_ml": "0", "ink_cents_per_litre": "18000"}),
    ("dtg-resolution-dot", {"dpi": "0", "dot_volume_pl": "12"}),
    ("dtg-garment-loading", {"load_seconds": "0", "print_seconds": "65", "unload_seconds": "12"}),
    ("dtg-wash-fastness", {"initial_density": "0", "washed_density": "1.32", "washes": "10"}),
    (
        "dtg-platen-size",
        {
            "print_width_cm": "0",
            "platen_width_cm": "40",
            "print_height_cm": "42",
            "platen_height_cm": "50",
        },
    ),
    ("dtg-ink-waste-flush", {"flush_ml": "0", "prints": "400", "ink_used_ml": "9200"}),
    ("dtg-colour-gamut", {"covered_colours": "0", "palette_colours": "50"}),
    ("dtg-pretreat-dry-time", {"wet_ml": "0", "evaporation_ml_per_minute": "7"}),
    ("dtg-batch-throughput", {"printers": "0", "prints_per_hour": "28", "shift_hours": "7.5"}),
]


@calc_refusals(REFUSALS)
def test_dtg_printing_models_refusals() -> None:
    """Zero on a positive parameter refuses with a typed code."""
