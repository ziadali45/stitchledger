"""Exact outcomes for sewing-room and finishing calculators.

Pins derive from the stated factors: thread split per stitch class,
fusing window 140-160 C / 2-4 bar / 10-20 s, needle table over sewn
weight, film weight at polyethylene density 0.92 g/cm3.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

SEWING_FINISHING_CASES = (
    calc_table(
        "stitch-density-convert",
        ("spi",),
        [
            (
                ("10",),
                {
                    "stitches_per_cm": "3.937",
                    "stitch_length_mm": "2.540",
                    "stitches_per_metre": 394,
                    "verdict": "standard",
                },
            ),
            (("14",), {"stitches_per_cm": "5.512", "stitch_length_mm": "1.814", "verdict": "fine"}),
        ],
    )
    + calc_table(
        "seam-thread-split",
        ("seam_metres_per_garment", "garments", "stitch_class"),
        [
            (
                ("8", "1000", None),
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
                ("6", "1000", "overlock5"),
                {
                    "needle_thread_m": "17640.0",
                    "looper_thread_m": "28350.0",
                    "total_thread_m": "74340.0",
                    "thread_m_per_garment": "74.34",
                },
            ),
        ],
    )
    + calc_table(
        "elastic-stretch-ratio",
        ("relaxed_cm", "stretched_cm"),
        [
            (
                ("60", "90"),
                {
                    "extension_cm": "30.00",
                    "stretch_pct": "50.00",
                    "recovered_length_cm": "61.50",
                    "permanent_growth_cm": "1.50",
                    "verdict": "working_stretch",
                },
            ),
            (
                ("60", "120"),
                {
                    "stretch_pct": "100.00",
                    "recovered_length_cm": "63.00",
                    "verdict": "over_stretched",
                },
            ),
        ],
    )
    + calc_table(
        "buttonhole-cycle-plan",
        ("buttonholes_per_garment", "cycle_seconds", "handling_seconds", "garments"),
        [
            (
                ("6", "4", "6", "1000"),
                {
                    "seconds_per_buttonhole": "10.0",
                    "buttonholes_total": 6000,
                    "garments_per_hour": "60.00",
                    "run_hours": "16.67",
                    "sewing_share_pct": "40.00",
                },
            )
        ],
    )
    + calc_table(
        "bartack-capacity-plan",
        (
            "bartacks_per_garment",
            "stitches_per_bartack",
            "machine_rpm",
            "handling_seconds",
            "garments",
        ),
        [
            (
                ("8", "42", "2000", "3", "1000"),
                {
                    "sewing_seconds_each": "1.260",
                    "seconds_per_bartack": "4.260",
                    "garments_per_hour": "105.63",
                    "run_hours": "9.47",
                    "sewing_share_pct": "29.58",
                },
            )
        ],
    )
    + calc_table(
        "fusing-press-plan",
        ("pieces_per_cycle", "cycle_seconds", "temp_c", "pressure_bar", "dwell_seconds"),
        [
            (
                ("4", "20", "150", "3", "15"),
                {
                    "pieces_per_hour": "720.00",
                    "pieces_per_shift": "5760.00",
                    "verdict": "fusing_window",
                },
            ),
            (("4", "20", "170", "3", "15"), {"verdict": "temperature_outside_window"}),
            (("4", "20", "150", "6", "15"), {"verdict": "pressure_outside_window"}),
        ],
    )
    + calc_table(
        "ironing-steam-use",
        ("garments", "steam_g_per_garment", "ironers"),
        [
            (
                ("5000", "80", "10"),
                {
                    "total_steam_kg": "400.0",
                    "steam_kg_per_ironer": "40.0",
                    "effective_ironers": "8.50",
                },
            )
        ],
    )
    + calc_table(
        "folding-throughput-plan",
        ("folders", "seconds_per_garment", "efficiency_bp", "garments"),
        [
            (
                ("6", "45", "8500", "5000"),
                {"garments_per_hour": "408.00", "hours_to_clear": "12.25", "folder_hours": "73.53"},
            )
        ],
    )
    + calc_table(
        "polybag-size-plan",
        ("folded_length_cm", "folded_width_cm", "folded_thickness_cm"),
        [
            (
                ("35", "25", "3"),
                {
                    "bag_width_cm": "30.0",
                    "bag_length_cm": "39.0",
                    "film_area_cm2": "2340.0",
                    "film_g_per_bag": "8.611",
                    "bags_per_kg_film": "116.13",
                },
            )
        ],
    )
    + calc_table(
        "hanger-pack-cube",
        ("garments", "garment_thickness_cm", "rail_length_cm", "carton_cbm"),
        [
            (
                ("500", "2", "100", "0.18"),
                {
                    "garments_per_rail": 50,
                    "rails_required": 10,
                    "last_rail_garments": 50,
                    "cbm_per_garment": "0.0036",
                    "total_cbm": "1.800",
                },
            ),
            (("520", "2", "100", "0.18"), {"rails_required": 11, "last_rail_garments": 20}),
        ],
    )
    + calc_table(
        "carton-seal-tape",
        ("carton_length_cm", "carton_width_cm", "carton_height_cm", "cartons"),
        [
            (
                ("60", "40", "40", "500"),
                {
                    "tape_m_per_carton": "1.600",
                    "total_tape_m": "800.0",
                    "rolls_required": 8,
                    "leftover_m": "0.0",
                },
            )
        ],
    )
    + calc_table(
        "desiccant-quantity-plan",
        ("carton_cbm", "cartons", "moisture_factor_g_per_cbm"),
        [
            (
                ("0.096", "500", None),
                {
                    "grams_per_carton": "11.5",
                    "sachets_per_carton": 2,
                    "total_sachets": 1000,
                    "total_desiccant_kg": "10.000",
                    "verdict": "standard_route",
                },
            ),
            (("0.096", "100", "200"), {"sachets_per_carton": 2, "verdict": "humid_route"}),
        ],
    )
    + calc_table(
        "needle-size-select",
        ("fabric_gsm", "plies"),
        [
            (
                ("180", "2"),
                {
                    "sewn_weight_gsm": "360.0",
                    "needle_nm_low": 75,
                    "needle_nm_high": 90,
                    "needle_nm_start": 82,
                    "verdict": "standard",
                },
            ),
            (("120", "1"), {"needle_nm_low": 65, "needle_nm_high": 75, "verdict": "fine"}),
            (
                ("400", "3"),
                {"sewn_weight_gsm": "1200.0", "needle_nm_start": 120, "verdict": "extra_heavy"},
            ),
        ],
    )
    + calc_table(
        "seam-strength-estimate",
        ("thread_tenacity_cn", "stitches_per_cm"),
        [
            (
                ("120", "4"),
                {
                    "strength_cn_per_cm": "816.0",
                    "strength_n_per_cm": "8.16",
                    "theoretical_cn_per_cm": "960.0",
                    "verdict": "weak",
                },
            ),
            (("300", "5"), {"strength_cn_per_cm": "2550.0", "verdict": "strong"}),
        ],
    )
)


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
