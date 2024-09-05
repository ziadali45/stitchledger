"""Exact outcomes for packing calculators."""

from __future__ import annotations

import pytest
from tests.conftest import refused_call

from stitchledger.engine import run_calc

CASES = [
    (
        "mixed-carton-solver",
        {
            "size_a": "250",
            "size_b": "500",
            "size_c": "250",
            "ratio_a": "1",
            "ratio_b": "2",
            "ratio_c": "1",
            "pieces_per_carton": "24",
        },
        {
            "ratio_cartons": 38,
            "total_cartons": 42,
            "solid_only_cartons": 43,
            "cartons_saved": 1,
            "part_cartons": 3,
            "fill_pct": "99.21",
        },
    ),
    (
        "mixed-carton-solver",
        {
            "size_a": "100",
            "size_b": "100",
            "size_c": "100",
            "ratio_a": "1",
            "ratio_b": "1",
            "ratio_c": "1",
            "pieces_per_carton": "30",
        },
        {"ratio_cartons": 10, "total_cartons": 10, "cartons_saved": 2, "fill_pct": "100.00"},
    ),
    (
        "carton-weight-check",
        {"pieces": "24", "garment_weight_kg": "0.4"},
        {
            "gross_weight_kg": "10.100",
            "headroom_kg": "14.900",
            "max_pieces_at_limit": 61,
            "verdict": "within_limit",
        },
    ),
    (
        "carton-weight-check",
        {"pieces": "72", "garment_weight_kg": "0.4"},
        {"gross_weight_kg": "29.300", "headroom_kg": "-4.300", "verdict": "overweight"},
    ),
    (
        "container-stowage",
        {
            "cartons": "1000",
            "carton_cbm": "0.06",
            "container_cbm": "67",
            "carton_kg": "10",
            "max_payload_kg": "28000",
        },
        {
            "cartons_per_container_by_volume": 1116,
            "cartons_per_container_by_weight": 2800,
            "limiting_factor": "volume",
            "containers": 1,
            "last_container_cartons": 1000,
            "last_container_fill_pct": "89.61",
        },
    ),
    (
        "container-stowage",
        {
            "cartons": "100",
            "carton_cbm": "0.06",
            "container_cbm": "67",
            "carton_kg": "400",
            "max_payload_kg": "28000",
        },
        {
            "cartons_per_container_by_weight": 70,
            "limiting_factor": "weight",
            "containers": 2,
            "last_container_cartons": 30,
            "last_container_fill_pct": "42.86",
        },
    ),
    (
        "freight-mode-split",
        {
            "pieces": "1000",
            "air_cents_per_piece": "300",
            "sea_cents_per_piece": "40",
            "air_share_bp": "2000",
        },
        {
            "air_pieces": 200,
            "sea_pieces": 800,
            "blended_cost_cents": "92000",
            "all_air_cost_cents": "300000",
            "saving_vs_all_air_cents": "208000",
            "blended_cents_per_piece": "92.00",
        },
    ),
    (
        "freight-mode-split",
        {
            "pieces": "333",
            "air_cents_per_piece": "300",
            "sea_cents_per_piece": "40",
            "air_share_bp": "1000",
        },
        # Air share rounds up: ceil(33.3) = 34 air pieces.
        {"air_pieces": 34, "sea_pieces": 299, "blended_cost_cents": "22160"},
    ),
    (
        "packing-labour",
        {"cartons": "42", "minutes_per_carton": "6", "packers": "2"},
        {
            "total_packing_minutes": "252.00",
            "cartons_per_packer_day": "80.00",
            "elapsed_days": "0.26",
            "whole_days": 1,
        },
    ),
    (
        "packing-labour",
        {"cartons": "500", "minutes_per_carton": "6", "packers": "2"},
        {"total_packing_minutes": "3000.00", "elapsed_days": "3.12", "whole_days": 4},
    ),
    (
        "shipment-volume-weight",
        {
            "pieces": "1000",
            "pieces_per_carton": "24",
            "carton_cbm": "0.06",
            "garment_weight_kg": "0.4",
        },
        {
            "cartons": 42,
            "last_carton_pieces": 16,
            "total_cbm": "2.520",
            "net_weight_kg": "400.000",
            "density_kg_per_cbm": "158.73",
        },
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_packing_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    result = run_calc(name, params)
    assert result["group"] == "planning"
    for key, value in expected.items():
        assert str(result[key]) == str(value), (name, key, result[key])


REFUSALS = [
    (
        "mixed-carton-solver",
        {
            "size_a": "10",
            "size_b": "10",
            "size_c": "10",
            "ratio_a": "0",
            "ratio_b": "0",
            "ratio_c": "0",
            "pieces_per_carton": "24",
        },
        "bad_ratio",
    ),
    (
        "container-stowage",
        {
            "cartons": "10",
            "carton_cbm": "100",
            "container_cbm": "67",
            "carton_kg": "10",
            "max_payload_kg": "28000",
        },
        "carton_exceeds_container",
    ),
    ("carton-weight-check", {"pieces": "0", "garment_weight_kg": "0.4"}, "out_of_range"),
]


@pytest.mark.parametrize(("name", "params", "code"), REFUSALS)
def test_packing_calculator_refusals(name: str, params: dict[str, str], code: str) -> None:
    error = refused_call(run_calc, name, params)
    assert error.code == code
    assert error.exit_code == 2
