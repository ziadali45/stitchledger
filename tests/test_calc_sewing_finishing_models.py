"""Exact outcomes for sewing-room and finishing calculators.

Pins derive from the stated factors: thread split per stitch class,
fusing window 140-160 C / 2-4 bar / 10-20 s, needle table over sewn
weight, film weight at polyethylene density 0.92 g/cm3.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

SEWING_FINISHING_CASES = [
    (
        "stitch-density-convert",
        {"spi": "10"},
        {
            "stitches_per_cm": "3.937",
            "stitch_length_mm": "2.540",
            "stitches_per_metre": 394,
            "verdict": "standard",
        },
    ),
    (
        "stitch-density-convert",
        {"spi": "14"},
        {"stitches_per_cm": "5.512", "stitch_length_mm": "1.814", "verdict": "fine"},
    ),
    (
        "seam-thread-split",
        {"seam_metres_per_garment": "8", "garments": "1000"},
        {
            "seam_metres": "8400.0",
            "needle_thread_m": "13440.0",
            "looper_thread_m": "13440.0",
            "cover_thread_m": "0.0",
            "total_thread_m": "26880.0",
            "thread_m_per_garment": "26.88",
        },
    ),
    (
        "seam-thread-split",
        {"seam_metres_per_garment": "6", "garments": "1000", "stitch_class": "overlock5"},
        {
            "needle_thread_m": "17640.0",
            "looper_thread_m": "28350.0",
            "total_thread_m": "74340.0",
            "thread_m_per_garment": "74.34",
        },
    ),
    (
        "elastic-stretch-ratio",
        {"relaxed_cm": "60", "stretched_cm": "90"},
        {
            "extension_cm": "30.00",
            "stretch_pct": "50.00",
            "recovered_length_cm": "61.50",
            "permanent_growth_cm": "1.50",
            "verdict": "working_stretch",
        },
    ),
    (
        "elastic-stretch-ratio",
        {"relaxed_cm": "60", "stretched_cm": "120"},
        {"stretch_pct": "100.00", "recovered_length_cm": "63.00", "verdict": "over_stretched"},
    ),
    (
        "buttonhole-cycle-plan",
        {
            "buttonholes_per_garment": "6",
            "cycle_seconds": "4",
            "handling_seconds": "6",
            "garments": "1000",
        },
        {
            "seconds_per_buttonhole": "10.0",
            "buttonholes_total": 6000,
            "garments_per_hour": "60.00",
            "run_hours": "16.67",
            "sewing_share_pct": "40.00",
        },
    ),
    (
        "bartack-capacity-plan",
        {
            "bartacks_per_garment": "8",
            "stitches_per_bartack": "42",
            "machine_rpm": "2000",
            "handling_seconds": "3",
            "garments": "1000",
        },
        {
            "sewing_seconds_each": "1.260",
            "seconds_per_bartack": "4.260",
            "garments_per_hour": "105.63",
            "run_hours": "9.47",
            "sewing_share_pct": "29.58",
        },
    ),
    (
        "fusing-press-plan",
        {
            "pieces_per_cycle": "4",
            "cycle_seconds": "20",
            "temp_c": "150",
            "pressure_bar": "3",
            "dwell_seconds": "15",
        },
        {"pieces_per_hour": "720.00", "pieces_per_shift": "5760.00", "verdict": "fusing_window"},
    ),
    (
        "fusing-press-plan",
        {
            "pieces_per_cycle": "4",
            "cycle_seconds": "20",
            "temp_c": "170",
            "pressure_bar": "3",
            "dwell_seconds": "15",
        },
        {"verdict": "temperature_outside_window"},
    ),
    (
        "fusing-press-plan",
        {
            "pieces_per_cycle": "4",
            "cycle_seconds": "20",
            "temp_c": "150",
            "pressure_bar": "6",
            "dwell_seconds": "15",
        },
        {"verdict": "pressure_outside_window"},
    ),
    (
        "ironing-steam-use",
        {"garments": "5000", "steam_g_per_garment": "80", "ironers": "10"},
        {"total_steam_kg": "400.0", "steam_kg_per_ironer": "40.0", "effective_ironers": "8.50"},
    ),
    (
        "folding-throughput-plan",
        {"folders": "6", "seconds_per_garment": "45", "efficiency_bp": "8500", "garments": "5000"},
        {"garments_per_hour": "408.00", "hours_to_clear": "12.25", "folder_hours": "73.53"},
    ),
    (
        "polybag-size-plan",
        {"folded_length_cm": "35", "folded_width_cm": "25", "folded_thickness_cm": "3"},
        {
            "bag_width_cm": "30.0",
            "bag_length_cm": "39.0",
            "film_area_cm2": "2340.0",
            "film_g_per_bag": "8.611",
            "bags_per_kg_film": "116.13",
        },
    ),
    (
        "hanger-pack-cube",
        {
            "garments": "500",
            "garment_thickness_cm": "2",
            "rail_length_cm": "100",
            "carton_cbm": "0.18",
        },
        {
            "garments_per_rail": 50,
            "rails_required": 10,
            "last_rail_garments": 50,
            "cbm_per_garment": "0.0036",
            "total_cbm": "1.800",
        },
    ),
    (
        "hanger-pack-cube",
        {
            "garments": "520",
            "garment_thickness_cm": "2",
            "rail_length_cm": "100",
            "carton_cbm": "0.18",
        },
        {"rails_required": 11, "last_rail_garments": 20},
    ),
    (
        "carton-seal-tape",
        {
            "carton_length_cm": "60",
            "carton_width_cm": "40",
            "carton_height_cm": "40",
            "cartons": "500",
        },
        {
            "tape_m_per_carton": "1.600",
            "total_tape_m": "800.0",
            "rolls_required": 8,
            "leftover_m": "0.0",
        },
    ),
    (
        "desiccant-quantity-plan",
        {"carton_cbm": "0.096", "cartons": "500"},
        {
            "grams_per_carton": "11.5",
            "sachets_per_carton": 2,
            "total_sachets": 1000,
            "total_desiccant_kg": "10.000",
            "verdict": "standard_route",
        },
    ),
    (
        "desiccant-quantity-plan",
        {"carton_cbm": "0.096", "moisture_factor_g_per_cbm": "200", "cartons": "100"},
        {"sachets_per_carton": 2, "verdict": "humid_route"},
    ),
    (
        "needle-size-select",
        {"fabric_gsm": "180", "plies": "2"},
        {
            "sewn_weight_gsm": "360.0",
            "needle_nm_low": 75,
            "needle_nm_high": 90,
            "needle_nm_start": 82,
            "verdict": "standard",
        },
    ),
    (
        "needle-size-select",
        {"fabric_gsm": "120", "plies": "1"},
        {"needle_nm_low": 65, "needle_nm_high": 75, "verdict": "fine"},
    ),
    (
        "needle-size-select",
        {"fabric_gsm": "400", "plies": "3"},
        {"sewn_weight_gsm": "1200.0", "needle_nm_start": 120, "verdict": "extra_heavy"},
    ),
    (
        "seam-strength-estimate",
        {"thread_tenacity_cn": "120", "stitches_per_cm": "4"},
        {
            "strength_cn_per_cm": "816.0",
            "strength_n_per_cm": "8.16",
            "theoretical_cn_per_cm": "960.0",
            "verdict": "weak",
        },
    ),
    (
        "seam-strength-estimate",
        {"thread_tenacity_cn": "300", "stitches_per_cm": "5"},
        {"strength_cn_per_cm": "2550.0", "verdict": "strong"},
    ),
]


@calc_cases(SEWING_FINISHING_CASES, group="production")
def test_sewing_finishing_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


SEWING_FINISHING_REFUSALS = [
    ("stitch-density-convert", {"spi": "0"}),
    (
        "seam-thread-split",
        {"seam_metres_per_garment": "8", "garments": "100", "stitch_class": "chainstitch"},
    ),
    ("elastic-stretch-ratio", {"relaxed_cm": "90", "stretched_cm": "60"}),
    (
        "hanger-pack-cube",
        {
            "garments": "10",
            "garment_thickness_cm": "120",
            "rail_length_cm": "100",
            "carton_cbm": "0.18",
        },
    ),
    ("needle-size-select", {"fabric_gsm": "0", "plies": "2"}),
    ("seam-strength-estimate", {"thread_tenacity_cn": "120", "stitches_per_cm": "0"}),
]


@calc_refusals(SEWING_FINISHING_REFUSALS)
def test_sewing_finishing_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""
