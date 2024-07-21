"""Sixth calculator batch: exact values and refusals."""

from __future__ import annotations

from decimal import Decimal

import pytest

from stitchledger.engine import list_calcs, run_calc
from stitchledger.errors import StitchError


def test_registry_totals() -> None:
    assert list_calcs()["total"] == 155
    for group, total in (("production", 45), ("quality", 34), ("finance", 36), ("planning", 40)):
        assert list_calcs(group)["total"] == total


def test_production_batch() -> None:
    marker = run_calc(
        "marker-length",
        {"consumption_m_per_garment": "1.2", "garments_per_lay": 50, "marker_efficiency_bp": 8500},
    )
    assert marker["net_fabric_m"] == Decimal("60.00")
    assert marker["marker_length_m"] == Decimal("70.59")
    assert marker["total_with_end_loss_m"] == Decimal("70.69")
    tickets = run_calc(
        "bundle-ticket-count", {"colour_size_cells": 12, "pieces_per_cell": 90, "bundle_size": 20}
    )
    assert tickets["tickets_per_cell"] == 5
    assert tickets["total_tickets"] == 60
    assert tickets["naive_tickets"] == 54
    assert tickets["extra_tickets_from_cells"] == 6


def test_quality_batch() -> None:
    escape = run_calc(
        "escape-cost",
        {
            "shipped_pieces": 10000,
            "defect_bp": 200,
            "detection_bp": 9000,
            "cost_cents_per_escape": 5000,
        },
    )
    assert escape["expected_escapes"] == Decimal("20.00")
    assert escape["expected_cost_cents"] == 100000
    assert escape["escapes_per_thousand"] == Decimal("2.00")
    assert escape["verdict"] == "escape_risk"
    drift = run_calc(
        "process-drift",
        {"early_defects": 10, "early_inspected": 1000, "late_defects": 30, "late_inspected": 1000},
    )
    assert drift["early_rate_pct"] == Decimal("1.00")
    assert drift["late_rate_pct"] == Decimal("3.00")
    assert drift["relative_drift_pct"] == Decimal("200.00")
    assert drift["verdict"] == "drifting"
    stable = run_calc(
        "process-drift",
        {"early_defects": 20, "early_inspected": 1000, "late_defects": 22, "late_inspected": 1000},
    )
    assert stable["verdict"] == "stable"


def test_finance_batch() -> None:
    credit = run_calc(
        "buyer-credit-limit",
        {"avg_monthly_paid_cents": 1000000, "open_order_cents": 3000000, "late_payment_bp": 1000},
    )
    assert credit["history_cap_cents"] == 2000000
    assert credit["book_cap_cents"] == 1500000
    assert credit["credit_limit_cents"] == 1350000
    assert credit["binding"] == "order_book"
    sensitivity = run_calc(
        "profit-sensitivity",
        {
            "price_cents": 625,
            "fabric_cents": 240,
            "labour_cents": 150,
            "other_cents": 100,
            "fabric_rise_bp": 1000,
            "efficiency_drop_bp": 1000,
        },
    )
    assert sensitivity["base_margin_pct"] == Decimal("21.60")
    assert sensitivity["fabric_rise_margin_pct"] == Decimal("17.76")
    assert sensitivity["efficiency_drop_margin_pct"] == Decimal("18.93")
    assert sensitivity["combined_margin_pct"] == Decimal("15.09")
    assert sensitivity["verdict"] == "resilient"


def test_planning_batch() -> None:
    pallet = run_calc(
        "pallet-pattern",
        {
            "pallet_length_cm": "120",
            "pallet_width_cm": "100",
            "carton_length_cm": "60",
            "carton_width_cm": "40",
            "layers": 5,
        },
    )
    assert pallet["cartons_per_layer"] == 4
    assert pallet["orientation"] == "straight"
    assert pallet["cartons_per_pallet"] == 20
    assert pallet["footprint_utilisation_pct"] == Decimal("80.00")
    with pytest.raises(StitchError) as caught:
        run_calc(
            "pallet-pattern",
            {
                "pallet_length_cm": "120",
                "pallet_width_cm": "100",
                "carton_length_cm": "130",
                "carton_width_cm": "110",
                "layers": 5,
            },
        )
    assert caught.value.code == "carton_exceeds_pallet"
    rollover = run_calc(
        "rollover-cost",
        {
            "cartons": 100,
            "storage_cents_per_carton_day": 50,
            "days_to_next_sailing": 7,
            "rebooking_cents": 10000,
            "order_value_cents": 625000,
            "penalty_bp": 100,
        },
    )
    assert rollover["storage_cents"] == 35000
    assert rollover["penalty_cents"] == 6250
    assert rollover["total_rollover_cents"] == 51250
