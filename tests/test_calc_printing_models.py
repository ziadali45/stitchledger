"""Exact outcomes for printing and decoration calculators.

Pins derive from the stated bases: ink per colour pass plus waste,
placement seconds over all placements, curing dwell as belt length
over speed, thread metres per thousand stitches, press cycle as
dwell plus handling, applique area over fabric width, and discharge
activator as a share of paste.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

PRINTING_CASES = [
    (
        "screen-print-ink-usage",
        {
            "garments": "5000",
            "colours": "4",
            "ink_grams_per_garment_colour": "6",
            "ink_cost_cents_per_kg": "1800",
        },
        {
            "net_ink_kg": "120.000",
            "total_ink_kg": "132.000",
            "ink_per_garment_grams": "26.40",
            "ink_cost_cents": 237600,
            "cost_per_garment_cents": "47.52",
            "verdict": "ink_costed",
        },
    ),
    (
        "print-placement-capacity",
        {
            "pieces": "5000",
            "placements_per_piece": "2",
            "seconds_per_placement": "20",
            "operators": "10",
        },
        {
            "total_placements": 10000,
            "operator_minutes_needed": "3333.3",
            "capacity_minutes": "3840.0",
            "operators_needed": 9,
            "utilisation_pct": "86.81",
            "verdict": "capacity_sufficient",
        },
    ),
    (
        "print-placement-capacity",
        {
            "pieces": "5000",
            "placements_per_piece": "2",
            "seconds_per_placement": "20",
            "operators": "5",
        },
        {
            "capacity_minutes": "1920.0",
            "operators_needed": 9,
            "utilisation_pct": "173.61",
            "verdict": "capacity_shortfall",
        },
    ),
    (
        "curing-tunnel-throughput",
        {
            "belt_length_m": "6",
            "belt_speed_m_per_min": "3",
            "pieces_per_metre": "4",
            "cure_seconds_required": "90",
        },
        {
            "dwell_seconds": "120.0",
            "dwell_margin_seconds": "30.0",
            "throughput_pieces_per_hour": "720.0",
            "max_belt_speed_m_per_min": "4.00",
            "max_throughput_pieces_per_hour": "960.0",
            "verdict": "cure_sufficient",
        },
    ),
    (
        "curing-tunnel-throughput",
        {
            "belt_length_m": "6",
            "belt_speed_m_per_min": "5",
            "pieces_per_metre": "4",
            "cure_seconds_required": "90",
        },
        {
            "dwell_seconds": "72.0",
            "dwell_margin_seconds": "-18.0",
            "throughput_pieces_per_hour": "1200.0",
            "verdict": "under_cured",
        },
    ),
    (
        "embroidery-thread-usage",
        {"stitches_per_piece": "8000", "pieces": "2000", "thread_metres_per_1000_stitches": "4.5"},
        {
            "net_thread_metres": "72000.0",
            "total_thread_metres": "77760.0",
            "thread_per_piece_metres": "38.88",
            "cones_needed": 16,
            "total_stitches": 16000000,
            "verdict": "thread_costed",
        },
    ),
    (
        "heat-transfer-press-plan",
        {"pieces": "3000", "press_seconds": "15", "load_unload_seconds": "10", "presses": "4"},
        {
            "cycle_seconds": "25.0",
            "handling_share_pct": "40.00",
            "capacity_per_press_shift": "979.2",
            "total_capacity_shift": "3916.8",
            "presses_needed": 4,
            "utilisation_pct": "76.59",
            "verdict": "capacity_sufficient",
        },
    ),
    (
        "heat-transfer-press-plan",
        {"pieces": "5000", "press_seconds": "15", "load_unload_seconds": "10", "presses": "4"},
        {
            "total_capacity_shift": "3916.8",
            "presses_needed": 6,
            "utilisation_pct": "127.66",
            "verdict": "capacity_shortfall",
        },
    ),
    (
        "applique-fabric-usage",
        {
            "pieces": "2000",
            "applique_area_cm2": "180",
            "fabric_width_cm": "150",
            "fabric_cost_cents_per_m": "650",
        },
        {
            "total_area_m2": "40.32",
            "fabric_metres": "26.88",
            "metres_per_piece": "0.0134",
            "fabric_cost_cents": 17472,
            "verdict": "applique_costed",
        },
    ),
    (
        "discharge-print-chemical",
        {
            "garments": "4000",
            "print_area_m2_per_garment": "0.06",
            "paste_grams_per_m2": "120",
            "paste_cost_cents_per_kg": "900",
        },
        {
            "total_print_area_m2": "240.00",
            "paste_kg": "28.800",
            "activator_grams": "1728.0",
            "paste_per_garment_grams": "7.20",
            "paste_cost_cents": 25920,
            "verdict": "discharge_costed",
        },
    ),
]


@calc_cases(PRINTING_CASES, group="production")
def test_printing_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


PRINTING_REFUSALS = [
    (
        "screen-print-ink-usage",
        {
            "garments": "100",
            "colours": "0",
            "ink_grams_per_garment_colour": "6",
            "ink_cost_cents_per_kg": "1800",
        },
    ),
    (
        "curing-tunnel-throughput",
        {
            "belt_length_m": "6",
            "belt_speed_m_per_min": "0",
            "pieces_per_metre": "4",
            "cure_seconds_required": "90",
        },
    ),
    (
        "discharge-print-chemical",
        {
            "garments": "100",
            "print_area_m2_per_garment": "0.06",
            "paste_grams_per_m2": "120",
            "activator_bp": "10000",
            "paste_cost_cents_per_kg": "900",
        },
    ),
]


@calc_refusals(PRINTING_REFUSALS)
def test_printing_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""
