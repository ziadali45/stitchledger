"""Exact outcomes for fabric-continuity calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

CONTINUITY_CASES = (
    calc_table(
        "roll-end-loss",
        ("required_m", "roll_length_m", "end_loss_m"),
        [
            (
                ("1000", "100", "1.5"),
                {
                    "usable_per_roll_m": "98.500",
                    "rolls_needed": 11,
                    "supplied_usable_m": "1083.500",
                    "leftover_m": "83.500",
                    "end_loss_total_m": "16.500",
                    "loss_share_pct": "1.50",
                    "verdict": "normal",
                },
            ),
            (
                ("1000", "30", "2"),
                {"rolls_needed": 36, "loss_share_pct": "6.67", "verdict": "heavy_end_loss"},
            ),
        ],
    )
    + calc_table(
        "splice-allowance",
        ("lay_length_m", "plies", "splice_overlap_m", "rolls_per_lay"),
        [
            (
                ("8", "50", "0.3", "3"),
                {
                    "splices_per_lay": 2,
                    "allowance_m": "30.000",
                    "lay_fabric_m": "400.000",
                    "total_with_splices_m": "430.000",
                    "allowance_share_pct": "7.50",
                    "verdict": "splice_heavy",
                },
            ),
            (
                ("8", "50", None, "1"),
                {"splices_per_lay": 0, "allowance_m": "0.000", "verdict": "normal"},
            ),
        ],
    )
    + calc_table(
        "shade-blend-ratio",
        ("lot_a_m", "lot_b_m", "target_m"),
        [
            (
                ("600", "400", "500"),
                {
                    "use_lot_a_m": "300.000",
                    "use_lot_b_m": "200.000",
                    "lot_a_share_pct": "60.00",
                    "plies_lot_a_per_10": 6,
                    "plies_lot_b_per_10": 4,
                    "verdict": "blend_evenly",
                },
            ),
            (
                ("600", "0", "500"),
                {"use_lot_a_m": "500.000", "plies_lot_a_per_10": 10, "verdict": "single_lot"},
            ),
        ],
    )
    + calc_table(
        "fabric-relaxation",
        ("required_m", "shrinkage_bp", "growth_bp"),
        [
            (
                ("1000", "500", "200"),
                {
                    "net_compensation_pct": "3.00",
                    "order_m": "1030.928",
                    "extra_m": "30.928",
                    "verdict": "compensate",
                },
            ),
            (
                ("1000", "200", "500"),
                {
                    "net_compensation_pct": "-3.00",
                    "order_m": "970.874",
                    "verdict": "growth_covers_shrinkage",
                },
            ),
        ],
    )
    + calc_table(
        "lay-length-optimiser",
        ("marker_length_m", "table_length_m", "plies"),
        [
            (
                ("8", "25", "50"),
                {
                    "lays_per_table": 3,
                    "table_tail_m": "1.000",
                    "table_utilisation_pct": "96.00",
                    "fabric_per_lay_m": "400.000",
                    "verdict": "efficient_table",
                },
            ),
            (
                ("30", "25", "50"),
                {"lays_per_table": 0, "steps_per_lay": 2, "verdict": "stepped_lay_required"},
            ),
            (
                ("6", "25", None),
                {"lays_per_table": 4, "table_tail_m": "1.000", "table_utilisation_pct": "96.00"},
            ),
        ],
    )
    + calc_table(
        "roll-width-utilisation",
        ("fabric_width_cm", "marker_width_cm", "selvedge_cm"),
        [
            (
                ("180", "172", "2"),
                {
                    "usable_width_cm": "176.00",
                    "waste_width_cm": "4.00",
                    "utilisation_pct": "97.73",
                    "verdict": "tight_marker",
                },
            ),
            (
                ("180", "178", "2"),
                {"shortfall_cm": "2.00", "utilisation_pct": "101.14", "verdict": "marker_too_wide"},
            ),
            (
                ("180", "150", None),
                {"waste_width_cm": "26.00", "utilisation_pct": "85.23", "verdict": "width_waste"},
            ),
        ],
    )
)


@calc_cases(CONTINUITY_CASES, "planning")
def test_continuity_calculator_exact_outcomes() -> None:
    pass


CONTINUITY_REFUSALS = [
    ("roll-end-loss", {"required_m": "100", "roll_length_m": "10", "end_loss_m": "10"}, "bad_roll"),
    ("shade-blend-ratio", {"lot_a_m": "100", "lot_b_m": "100", "target_m": "500"}, "shortfall"),
    (
        "roll-width-utilisation",
        {"fabric_width_cm": "10", "marker_width_cm": "8", "selvedge_cm": "5"},
        "bad_width",
    ),
]


@calc_refusals(CONTINUITY_REFUSALS)
def test_continuity_calculator_refusals() -> None:
    pass
