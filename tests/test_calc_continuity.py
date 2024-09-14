"""Exact outcomes for fabric-continuity calculators."""

from __future__ import annotations

import pytest
from tests.conftest import refused_call

from stitchledger.engine import run_calc

CASES = [
    (
        "roll-end-loss",
        {"required_m": "1000", "roll_length_m": "100", "end_loss_m": "1.5"},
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
        "roll-end-loss",
        {"required_m": "1000", "roll_length_m": "30", "end_loss_m": "2"},
        {"rolls_needed": 36, "loss_share_pct": "6.67", "verdict": "heavy_end_loss"},
    ),
    (
        "splice-allowance",
        {"lay_length_m": "8", "plies": "50", "splice_overlap_m": "0.3", "rolls_per_lay": "3"},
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
        "splice-allowance",
        {"lay_length_m": "8", "plies": "50", "rolls_per_lay": "1"},
        {"splices_per_lay": 0, "allowance_m": "0.000", "verdict": "normal"},
    ),
    (
        "shade-blend-ratio",
        {"lot_a_m": "600", "lot_b_m": "400", "target_m": "500"},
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
        "shade-blend-ratio",
        {"lot_a_m": "600", "lot_b_m": "0", "target_m": "500"},
        {"use_lot_a_m": "500.000", "plies_lot_a_per_10": 10, "verdict": "single_lot"},
    ),
    (
        # Net 3% shrinkage: order 1000 / 0.97 = 1030.928m.
        "fabric-relaxation",
        {"required_m": "1000", "shrinkage_bp": "500", "growth_bp": "200"},
        {
            "net_compensation_pct": "3.00",
            "order_m": "1030.928",
            "extra_m": "30.928",
            "verdict": "compensate",
        },
    ),
    (
        "fabric-relaxation",
        {"required_m": "1000", "shrinkage_bp": "200", "growth_bp": "500"},
        {
            "net_compensation_pct": "-3.00",
            "order_m": "970.874",
            "verdict": "growth_covers_shrinkage",
        },
    ),
    (
        "lay-length-optimiser",
        {"marker_length_m": "8", "table_length_m": "25", "plies": "50"},
        {
            "lays_per_table": 3,
            "table_tail_m": "1.000",
            "table_utilisation_pct": "96.00",
            "fabric_per_lay_m": "400.000",
            "verdict": "efficient_table",
        },
    ),
    (
        "lay-length-optimiser",
        {"marker_length_m": "30", "table_length_m": "25", "plies": "50"},
        {"lays_per_table": 0, "steps_per_lay": 2, "verdict": "stepped_lay_required"},
    ),
    (
        "lay-length-optimiser",
        {"marker_length_m": "6", "table_length_m": "25"},
        {"lays_per_table": 4, "table_tail_m": "1.000", "table_utilisation_pct": "96.00"},
    ),
    (
        "roll-width-utilisation",
        {"fabric_width_cm": "180", "marker_width_cm": "172", "selvedge_cm": "2"},
        {
            "usable_width_cm": "176.00",
            "waste_width_cm": "4.00",
            "utilisation_pct": "97.73",
            "verdict": "tight_marker",
        },
    ),
    (
        "roll-width-utilisation",
        {"fabric_width_cm": "180", "marker_width_cm": "178", "selvedge_cm": "2"},
        {"shortfall_cm": "2.00", "utilisation_pct": "101.14", "verdict": "marker_too_wide"},
    ),
    (
        "roll-width-utilisation",
        {"fabric_width_cm": "180", "marker_width_cm": "150"},
        {"waste_width_cm": "26.00", "utilisation_pct": "85.23", "verdict": "width_waste"},
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_continuity_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    result = run_calc(name, params)
    assert result["group"] == "planning"
    for key, value in expected.items():
        assert str(result[key]) == str(value), (name, key, result[key])


REFUSALS = [
    ("roll-end-loss", {"required_m": "100", "roll_length_m": "10", "end_loss_m": "10"}, "bad_roll"),
    ("shade-blend-ratio", {"lot_a_m": "100", "lot_b_m": "100", "target_m": "500"}, "shortfall"),
    (
        "roll-width-utilisation",
        {"fabric_width_cm": "10", "marker_width_cm": "8", "selvedge_cm": "5"},
        "bad_width",
    ),
]


@pytest.mark.parametrize(("name", "params", "code"), REFUSALS)
def test_continuity_calculator_refusals(name: str, params: dict[str, str], code: str) -> None:
    error = refused_call(run_calc, name, params)
    assert error.code == code
    assert error.exit_code == 2
