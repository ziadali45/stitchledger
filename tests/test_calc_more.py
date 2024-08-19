"""Exact outcomes for the round-2 calculator batch."""

from __future__ import annotations

import pytest
from tests.conftest import refused_call

from stitchledger.engine import run_calc

CASES = [
    (
        "bundle-throughput",
        {"pitch_minutes": "0.5", "bundle_size": "50"},
        {"pieces_per_shift": "960.00", "bundles_per_shift": "19.20", "minutes_per_bundle": "25.00"},
    ),
    (
        "cutting-waste",
        {
            "marker_length_m": "6.5",
            "fabric_width_m": "1.8",
            "pattern_area_m2": "0.85",
            "garments_in_marker": "12",
        },
        {"waste_m2": "1.5000", "waste_pct": "12.82", "efficiency_pct": "87.18"},
    ),
    (
        "balance-loss",
        {"total_smv": "12.5", "operators": "25", "pitch_minutes": "0.6"},
        {"ideal_pieces": "960.00", "actual_pieces": "800.00", "lost_pieces": "160.00"},
    ),
    (
        "first-pass-yield",
        {"inspected": "1000", "passed_first_time": "940"},
        {"first_pass_yield_pct": "94.00", "rework_units": 60, "verdict": "watch"},
    ),
    (
        "shade-band",
        {"delta_e": "1.8"},
        {"utilisation_pct": "120.00", "band": "slight", "verdict": "borderline"},
    ),
    (
        "measurement-tolerance",
        {"spec_cm": "100", "actual_cm": "101.2", "tolerance_cm": "1"},
        {"deviation_cm": "1.20", "within_tolerance": False, "verdict": "fail"},
    ),
    (
        "quote-price",
        {"cost_cents": "393", "margin_bp": "2000", "commission_bp": "500"},
        {"price_cents": 524, "price_usd": "5.24", "margin_cents": 105, "commission_cents": 27},
    ),
    (
        "payment-terms-cost",
        {"amount_cents": "625000", "terms_days": "90", "annual_rate_bp": "1200"},
        {"financing_cost_cents": 18494, "effective_price_cents": 606506, "cost_pct": "2.96"},
    ),
    (
        "freight-per-garment",
        {"container_cost_cents": "300000", "pieces": "8000", "capacity_pieces": "10000"},
        {"freight_per_garment_cents": "37.50", "fill_pct": "80.00", "wasted_freight_cents": 60000},
    ),
    (
        "operators-for-date",
        {"quantity": "10000", "smv_minutes": "12.5", "working_days": "10"},
        {"operators_required": 33, "utilisation_pct": "98.64"},
    ),
    (
        "critical-path",
        {
            "fabric_days": "45",
            "trim_days": "30",
            "cutting_days": "5",
            "sewing_days": "20",
            "finishing_days": "7",
            "buffer_days": "5",
        },
        {"material_days": 45, "critical_material": "fabric", "total_lead_days": 82},
    ),
    (
        "carton-weight",
        {
            "pieces": "24",
            "garment_weight_kg": "0.25",
            "packaging_weight_kg": "0.5",
            "limit_kg": "6",
        },
        {"gross_weight_kg": "6.500", "pieces_to_remove": 2, "verdict": "overweight"},
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), CASES)
def test_new_calculator_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    result = run_calc(name, params)
    for key, value in expected.items():
        assert str(result[key]) == str(value), (name, key, result[key])


@pytest.mark.parametrize(
    ("name", "params"),
    [
        ("bundle-throughput", {"pitch_minutes": "0.5", "bundle_size": "0"}),
        (
            "cutting-waste",
            {
                "marker_length_m": "1",
                "fabric_width_m": "1",
                "pattern_area_m2": "2",
                "garments_in_marker": "1",
            },
        ),
        ("balance-loss", {"total_smv": "12.5", "operators": "25", "pitch_minutes": "0.4"}),
        ("first-pass-yield", {"inspected": "10", "passed_first_time": "11"}),
        ("quote-price", {"cost_cents": "100", "margin_bp": "9000", "commission_bp": "1000"}),
        (
            "freight-per-garment",
            {"container_cost_cents": "100", "pieces": "11", "capacity_pieces": "10"},
        ),
        ("operators-for-date", {"quantity": "10", "smv_minutes": "1", "working_days": "0"}),
    ],
)
def test_new_calculator_refusals(name: str, params: dict[str, str]) -> None:
    error = refused_call(run_calc, name, params)
    assert error.code == "out_of_range"
    assert error.exit_code == 2


def test_calc_decorator_derives_name_and_param_kinds() -> None:
    from stitchledger.engine import Values, grouped

    group = grouped("planning")

    @group("quantity:i rate:m share:bp=250 label:t ratio=1.5")
    def widget_cost(values: Values) -> dict[str, object]:
        """Widget cost summary."""
        return {}

    (calc,) = group.calcs
    assert calc.name == "widget-cost"
    assert calc.group == "planning"
    assert calc.summary == "Widget cost summary."
    kinds = {param.name: (param.kind, param.required, param.default) for param in calc.params}
    assert kinds == {
        "quantity": ("int", True, ""),
        "rate": ("money", True, ""),
        "share": ("bp", False, "250"),
        "label": ("text", True, ""),
        "ratio": ("decimal", False, "1.5"),
    }

    @group("quantity:i", name="explicit-name")
    def other(values: Values) -> dict[str, object]:
        return {}

    assert group.calcs[1].name == "explicit-name"


def test_calc_decorator_refuses_bad_param_spec() -> None:
    from tests.conftest import refused_call

    from stitchledger.engine import Values, grouped

    group = grouped("planning")

    def declare() -> None:
        @group("quantity:wat")
        def broken(values: Values) -> dict[str, object]:
            return {}

    error = refused_call(declare)
    assert error.code == "bad_param_spec"
