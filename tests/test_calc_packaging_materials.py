"""Exact outcomes for packaging material calculators.

Pins derive from the stated bases: burst as total grammage times
the stated factor, film weight as two layers of area times gauge
times density, wrap passes from height over effective coverage,
tissue weight from area times grammage, label yield from annulus
area over thickness and pitch, and void as carton less garment
volume.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

PACKAGING_CASES = [
    (
        "carton-board-burst-strength",
        {"board_gsm": "200", "plies": "5"},
        {
            "total_board_gsm": "1000.0",
            "estimated_burst_kpa": "1200.0",
            "margin_pct": "50.00",
            "gsm_needed_per_ply": "133.3",
            "verdict": "burst_adequate",
        },
    ),
    (
        "carton-board-burst-strength",
        {"board_gsm": "150", "plies": "3"},
        {"estimated_burst_kpa": "540.0", "margin_pct": "-32.50", "verdict": "burst_shortfall"},
    ),
    (
        "polybag-film-weight",
        {
            "length_cm": "40",
            "width_cm": "30",
            "thickness_micron": "30",
            "pieces": "10000",
            "film_cost_cents_per_kg": "220",
        },
        {
            "bag_area_m2": "0.1200",
            "grams_per_bag": "6.62",
            "total_film_kg": "66.240",
            "film_cost_cents": 14573,
            "cost_per_bag_cents": "1.46",
            "verdict": "film_costed",
        },
    ),
    (
        "stretch-wrap-usage",
        {
            "pallet_length_m": "1.2",
            "pallet_width_m": "1.0",
            "pallet_height_m": "1.5",
            "film_width_m": "0.5",
        },
        {
            "passes_needed": 6,
            "effective_coverage_m": "0.250",
            "film_length_m": "26.40",
            "film_area_m2": "13.20",
            "film_weight_kg": "0.243",
            "verdict": "wrap_costed",
        },
    ),
    (
        "tissue-paper-usage",
        {
            "garments": "5000",
            "sheets_per_garment": "2",
            "sheet_length_cm": "50",
            "sheet_width_cm": "40",
            "tissue_gsm": "20",
            "tissue_cost_cents_per_kg": "180",
        },
        {
            "total_sheets": 10000,
            "total_area_m2": "2000.00",
            "total_tissue_kg": "40.000",
            "grams_per_garment": "8.00",
            "tissue_cost_cents": 7200,
            "verdict": "tissue_costed",
        },
    ),
    (
        "hangtag-string-length",
        {
            "tags": "10000",
            "loop_cm": "12",
            "knot_allowance_cm": "3",
            "string_cost_cents_per_metre": "2",
        },
        {
            "cut_length_cm": "15.0",
            "total_string_metres": "1575.0",
            "string_cost_cents": 3150,
            "cost_per_tag_cents": "0.32",
            "verdict": "string_costed",
        },
    ),
    (
        "label-roll-yield",
        {
            "labels": "20000",
            "label_pitch_mm": "32",
            "core_diameter_mm": "76",
            "outer_diameter_mm": "200",
        },
        {
            "film_length_metres": "448.0",
            "labels_per_roll": 13999,
            "rolls_needed": 2,
            "leftover_labels": 7998,
            "verdict": "roll_yield_planned",
        },
    ),
    (
        "carton-void-fill",
        {"carton_cbm": "0.096", "garment_cbm_per_piece": "0.002", "pieces": "45"},
        {
            "garment_volume_cbm": "0.090",
            "void_cbm": "0.006",
            "utilisation_pct": "93.75",
            "fill_weight_kg": "0.072",
            "pieces_at_full_carton": 48,
            "verdict": "well_filled",
        },
    ),
    (
        "carton-void-fill",
        {"carton_cbm": "0.096", "garment_cbm_per_piece": "0.002", "pieces": "20"},
        {
            "void_cbm": "0.056",
            "utilisation_pct": "41.67",
            "fill_weight_kg": "0.672",
            "verdict": "void_heavy",
        },
    ),
]


@calc_cases(PACKAGING_CASES, group="planning")
def test_packaging_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


PACKAGING_REFUSALS = [
    ("carton-board-burst-strength", {"board_gsm": "0", "plies": "5"}),
    (
        "label-roll-yield",
        {
            "labels": "100",
            "label_pitch_mm": "32",
            "core_diameter_mm": "200",
            "outer_diameter_mm": "200",
        },
    ),
    ("carton-void-fill", {"carton_cbm": "0.096", "garment_cbm_per_piece": "0.002", "pieces": "60"}),
]


@calc_refusals(PACKAGING_REFUSALS)
def test_packaging_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""
