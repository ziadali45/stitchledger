"""Exact outcomes for the third calculator batch (86 calculators)."""

from __future__ import annotations

import pytest
from tests.conftest import case_table, refused_call

from stitchledger.engine import registry, run_calc

BATCH3_CASES = case_table(
    (
        "needle-break-rate",
        ("breaks", "pieces", "operator_hours"),
        (
            "breaks_per_thousand_pieces",
            "breaks_per_operator_hour",
            "pieces_between_breaks",
            "verdict",
        ),
        [(("12", "8000", "200"), ("1.5000", "0.0600", "666.67", "investigate"))],
    ),
    (
        "needle-break-rate",
        ("breaks", "pieces", "operator_hours"),
        ("breaks_per_thousand_pieces", "verdict"),
        [(("0", "8000", "200"), ("0.0000", "normal"))],
    ),
    (
        "machine-utilisation",
        ("machines", "downtime_minutes_per_machine"),
        ("available_machine_minutes", "running_machine_minutes", "utilisation_pct"),
        [(("25", "48"), ("12000.00", "10800.00", "90.00"))],
    ),
    (
        "changeover-loss",
        ("changeovers", "minutes_per_changeover", "pitch_minutes"),
        ("lost_minutes", "pieces_lost", "pieces_remaining_capacity", "loss_pct"),
        [(("2", "45", "0.5"), ("90.00", "180.00", "780.00", "18.75"))],
    ),
    (
        "p-chart-limits",
        ("total_inspected", "total_defects", "subgroup_size"),
        ("centre_line_pct", "upper_limit_pct", "lower_limit_pct"),
        [(("10000", "200", "100"), ("2.0000", "6.2000", "0.0000"))],
    ),
    (
        "kappa-agreement",
        ("observed_agreement_bp", "expected_agreement_bp"),
        ("kappa", "verdict"),
        [
            (("9000", "7000"), ("0.6667", "substantial")),
            (("5000", "6000"), ("-0.2500", "worse_than_chance")),
        ],
    ),
    (
        "tolerance-stack",
        ("tolerance_each_mm", "components", "clearance_mm"),
        ("worst_case_mm", "rss_mm", "worst_case_margin_mm", "verdict"),
        [(("2", "4", "5"), ("8.0000", "4.0000", "-3.0000", "fits_statistically"))],
    ),
    (
        "tolerance-stack",
        ("tolerance_each_mm", "components", "clearance_mm"),
        ("verdict", "worst_case_margin_mm"),
        [(("1", "4", "5"), ("fits_worst_case", "1.0000"))],
    ),
    (
        "factoring-cost",
        ("invoice_cents", "fee_bp", "annual_rate_bp", "days"),
        (
            "advance_cents",
            "fee_cents",
            "interest_cents",
            "total_cost_cents",
            "net_received_now_cents",
            "cost_pct_of_invoice",
        ),
        [(("10000.00", "150", "1200", "60"), (800000, 15000, 16000, 31000, 785000, "3.10"))],
    ),
    (
        "duty-drawback",
        ("duty_paid_cents", "drawback_bp", "pieces"),
        ("refund_cents", "retained_duty_cents", "retained_per_garment_cents"),
        [(("5000.00", "9000", "1000"), (450000, 50000, "50.00"))],
    ),
    (
        "price-escalation",
        (
            "base_price_cents",
            "fabric_share_bp",
            "fabric_inflation_bp",
            "labour_share_bp",
            "labour_inflation_bp",
        ),
        ("blended_increase_bp", "increase_cents", "new_price_cents", "new_price_usd"),
        [(("6.25", "5000", "1000", "3000", "500"), ("650.00", 41, 666, "6.66"))],
    ),
    (
        "ramp-up-output",
        ("start_daily_pieces", "target_daily_pieces", "ramp_days"),
        ("ramp_total_pieces", "average_daily_pieces", "shortfall_pieces", "daily_step_pieces"),
        [(("400", "1000", "11"), ("7700.00", "700.00", "3300.00", "60.00"))],
    ),
    (
        "bottleneck-relief",
        ("bottleneck_cycle_minutes", "next_cycle_minutes"),
        ("current_pieces_per_shift", "relieved_pieces_per_shift", "gain_pieces", "gain_pct"),
        [(("0.6", "0.5"), ("800.00", "960.00", "160.00", "20.00"))],
    ),
    (
        "shipment-consolidation",
        ("orders", "cartons_per_order", "cartons_per_container", "handling_cents_per_shipment"),
        ("total_cartons", "consolidated_containers", "saving_cents", "last_container_fill_pct"),
        [(("6", "40", "100", "250.00"), (240, 3, 75000, "40.00"))],
    ),
)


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
    assert len(calcs) == 1231
    groups: dict[str, int] = {}
    for calc in calcs.values():
        groups[calc.group] = groups.get(calc.group, 0) + 1
    assert groups == {"production": 560, "quality": 317, "finance": 132, "planning": 222}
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
