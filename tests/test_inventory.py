"""Inventory valuation and committed-value outcomes."""

from __future__ import annotations

from tests.conftest import Cli, fabric_roll, inspect_roll_ok, reserve, trim_stock


def test_inventory_value_fabric_trim_remnant(factory: Cli) -> None:
    trim_stock(factory, 500)
    factory.create("remnant", code="REM-1", metres="50")
    inventory_value_result = factory.ok("fabric inventory-value")
    assert inventory_value_result["verdict"] == "valued"
    # R-1: 1500 m at the FAB-1 BOM price of 200 cents.
    assert inventory_value_result["fabric_value_cents"] == 300000
    assert inventory_value_result["trim_value_cents"] == 5000
    assert inventory_value_result["trim_pieces"] == 500
    assert inventory_value_result["remnant_metres"] == "50.00"
    assert inventory_value_result["remnant_value_cents"] == 10000
    assert inventory_value_result["total_value_cents"] == 315000
    assert inventory_value_result["rolls_by_status"] == [
        {"status": "received", "rolls": 1, "metres": "1500.00", "value_cents": 300000}
    ]


def test_inventory_value_unpriced_fabric_named(factory: Cli) -> None:
    fabric_roll(
        factory,
        "R-X1",
        supplier="Beta Mills",
        fabric_code="FAB-X",
        length_m="100",
        colour="black",
        shade_lot="S9",
        received_date="2026-01-12",
    )
    inventory_value_result = factory.refused("fabric inventory-value")
    assert inventory_value_result["verdict"] == "unpriced_present"
    assert inventory_value_result["unpriced_metres"] == "100.00"
    assert inventory_value_result["unpriced_fabric_codes"] == ["FAB-X"]
    assert inventory_value_result["total_value_cents"] == 300000


def test_committed_value_held_then_issued(factory: Cli) -> None:
    inspect_roll_ok(factory)
    reserve(factory, "RES-1", "1236")
    held = factory.ok("purchase-order committed-value", key="PO-1")
    assert held["held_metres"] == "1236.00"
    assert held["issued_metres"] == "0.00"
    assert held["committed_value_cents"] == 247200
    assert held["order_value_cents"] == 625000
    assert held["committed_share_pct"] == "39.55"
    factory.ok("reservation issue", key="RES-1")
    issued = factory.ok("purchase-order committed-value", key="PO-1")
    assert issued["held_metres"] == "0.00"
    assert issued["issued_metres"] == "1236.00"
    assert issued["committed_value_cents"] == 247200


def test_committed_value_none_reserved(factory: Cli) -> None:
    committed_value_result = factory.ok("purchase-order committed-value", key="PO-1")
    assert committed_value_result["committed_value_cents"] == 0
    assert committed_value_result["committed_share_pct"] == "0.00"
    assert committed_value_result["verdict"] == "valued"
