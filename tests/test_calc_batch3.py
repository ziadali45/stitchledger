"""Exact outcomes for the third calculator batch (86 calculators)."""

from __future__ import annotations

import pytest
from tests.conftest import refused_call

from stitchledger.engine import registry, run_calc

BATCH3_CASES = [
    (
        "needle-break-rate",
        {"breaks": "12", "pieces": "8000", "operator_hours": "200"},
        {
            "breaks_per_thousand_pieces": "1.5000",
            "breaks_per_operator_hour": "0.0600",
            "pieces_between_breaks": "666.67",
            "verdict": "investigate",
        },
    ),
    (
        "needle-break-rate",
        {"breaks": "0", "pieces": "8000", "operator_hours": "200"},
        {"breaks_per_thousand_pieces": "0.0000", "verdict": "normal"},
    ),
    (
        "machine-utilisation",
        {"machines": "25", "downtime_minutes_per_machine": "48"},
        {
            "available_machine_minutes": "12000.00",
            "running_machine_minutes": "10800.00",
            "utilisation_pct": "90.00",
        },
    ),
    (
        "changeover-loss",
        {"changeovers": "2", "minutes_per_changeover": "45", "pitch_minutes": "0.5"},
        {
            "lost_minutes": "90.00",
            "pieces_lost": "180.00",
            "pieces_remaining_capacity": "780.00",
            "loss_pct": "18.75",
        },
    ),
    (
        "p-chart-limits",
        {"total_inspected": "10000", "total_defects": "200", "subgroup_size": "100"},
        {"centre_line_pct": "2.0000", "upper_limit_pct": "6.2000", "lower_limit_pct": "0.0000"},
    ),
    (
        "kappa-agreement",
        {"observed_agreement_bp": "9000", "expected_agreement_bp": "7000"},
        {"kappa": "0.6667", "verdict": "substantial"},
    ),
    (
        "kappa-agreement",
        {"observed_agreement_bp": "5000", "expected_agreement_bp": "6000"},
        {"kappa": "-0.2500", "verdict": "worse_than_chance"},
    ),
    (
        "tolerance-stack",
        {"tolerance_each_mm": "2", "components": "4", "clearance_mm": "5"},
        {
            "worst_case_mm": "8.0000",
            "rss_mm": "4.0000",
            "worst_case_margin_mm": "-3.0000",
            "verdict": "fits_statistically",
        },
    ),
    (
        "tolerance-stack",
        {"tolerance_each_mm": "1", "components": "4", "clearance_mm": "5"},
        {"verdict": "fits_worst_case", "worst_case_margin_mm": "1.0000"},
    ),
    (
        "factoring-cost",
        {"invoice_cents": "10000.00", "fee_bp": "150", "annual_rate_bp": "1200", "days": "60"},
        {
            "advance_cents": 800000,
            "fee_cents": 15000,
            "interest_cents": 16000,
            "total_cost_cents": 31000,
            "net_received_now_cents": 785000,
            "cost_pct_of_invoice": "3.10",
        },
    ),
    (
        "duty-drawback",
        {"duty_paid_cents": "5000.00", "drawback_bp": "9000", "pieces": "1000"},
        {
            "refund_cents": 450000,
            "retained_duty_cents": 50000,
            "retained_per_garment_cents": "50.00",
        },
    ),
    (
        "price-escalation",
        {
            "base_price_cents": "6.25",
            "fabric_share_bp": "5000",
            "fabric_inflation_bp": "1000",
            "labour_share_bp": "3000",
            "labour_inflation_bp": "500",
        },
        {
            "blended_increase_bp": "650.00",
            "increase_cents": 41,
            "new_price_cents": 666,
            "new_price_usd": "6.66",
        },
    ),
    (
        "ramp-up-output",
        {"start_daily_pieces": "400", "target_daily_pieces": "1000", "ramp_days": "11"},
        {
            "ramp_total_pieces": "7700.00",
            "average_daily_pieces": "700.00",
            "shortfall_pieces": "3300.00",
            "daily_step_pieces": "60.00",
        },
    ),
    (
        "bottleneck-relief",
        {"bottleneck_cycle_minutes": "0.6", "next_cycle_minutes": "0.5"},
        {
            "current_pieces_per_shift": "800.00",
            "relieved_pieces_per_shift": "960.00",
            "gain_pieces": "160.00",
            "gain_pct": "20.00",
        },
    ),
    (
        "shipment-consolidation",
        {
            "orders": "6",
            "cartons_per_order": "40",
            "cartons_per_container": "100",
            "handling_cents_per_shipment": "250.00",
        },
        {
            "total_cartons": 240,
            "consolidated_containers": 3,
            "saving_cents": 75000,
            "last_container_fill_pct": "40.00",
        },
    ),
]


@pytest.mark.parametrize(("name", "params", "expected"), BATCH3_CASES)
def test_batch3_exact_outcomes(
    name: str, params: dict[str, str], expected: dict[str, object]
) -> None:
    batch3_exact_result = run_calc(name, params)
    for key, batch3_exact_value in expected.items():
        assert str(batch3_exact_result[key]) == str(batch3_exact_value), (
            name,
            key,
            batch3_exact_result[key],
        )


def test_registry_surface() -> None:
    calcs = registry()
    assert len(calcs) == 1055
    groups: dict[str, int] = {}
    for calc in calcs.values():
        groups[calc.group] = groups.get(calc.group, 0) + 1
    assert groups == {"production": 424, "quality": 277, "finance": 132, "planning": 222}
    assert all(calc.summary for calc in calcs.values())


@pytest.mark.parametrize(
    ("name", "params"),
    [
        ("needle-break-rate", {"breaks": "1", "pieces": "0", "operator_hours": "10"}),
        ("machine-utilisation", {"machines": "25", "downtime_minutes_per_machine": "481"}),
        (
            "changeover-loss",
            {"changeovers": "20", "minutes_per_changeover": "45", "pitch_minutes": "0.5"},
        ),
        (
            "p-chart-limits",
            {"total_inspected": "100", "total_defects": "101", "subgroup_size": "10"},
        ),
        ("kappa-agreement", {"observed_agreement_bp": "9000", "expected_agreement_bp": "10000"}),
        ("tolerance-stack", {"tolerance_each_mm": "2", "components": "0", "clearance_mm": "5"}),
        (
            "factoring-cost",
            {"invoice_cents": "0", "fee_bp": "150", "annual_rate_bp": "1200", "days": "60"},
        ),
        ("duty-drawback", {"duty_paid_cents": "100.00", "drawback_bp": "9000", "pieces": "0"}),
        (
            "price-escalation",
            {
                "base_price_cents": "6.25",
                "fabric_share_bp": "7000",
                "fabric_inflation_bp": "1000",
                "labour_share_bp": "4000",
                "labour_inflation_bp": "500",
            },
        ),
        (
            "ramp-up-output",
            {"start_daily_pieces": "1200", "target_daily_pieces": "1000", "ramp_days": "5"},
        ),
        ("bottleneck-relief", {"bottleneck_cycle_minutes": "0.5", "next_cycle_minutes": "0.6"}),
        (
            "shipment-consolidation",
            {
                "orders": "0",
                "cartons_per_order": "40",
                "cartons_per_container": "100",
                "handling_cents_per_shipment": "250.00",
            },
        ),
    ],
)
def test_batch3_refusals(name: str, params: dict[str, str]) -> None:
    error = refused_call(run_calc, name, params)
    assert error.exit_code == 2
