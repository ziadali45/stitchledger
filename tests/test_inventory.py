"""Inventory valuation and committed-value outcomes."""

from __future__ import annotations

from tests.conftest import Cli, inspect_roll_ok, reserve, trim_stock


def test_inventory_value_fabric_trim_remnant(factory: Cli) -> None:
    trim_stock(factory, 500)
    factory.ok(
        "remnant create", code="REM-1", roll_id="R-1", metres="50", colour="navy", shade_lot="S1"
    )
    result = factory.ok("fabric inventory-value")
    assert result["verdict"] == "valued"
    # R-1: 1500 m at the FAB-1 BOM price of 200 cents.
    assert result["fabric_value_cents"] == 300000
    assert result["trim_value_cents"] == 5000
    assert result["trim_pieces"] == 500
    assert result["remnant_metres"] == "50.00"
    assert result["remnant_value_cents"] == 10000
    assert result["total_value_cents"] == 315000
    assert result["rolls_by_status"] == [
        {"status": "received", "rolls": 1, "metres": "1500.00", "value_cents": 300000}
    ]


def test_inventory_value_unpriced_fabric_named(factory: Cli) -> None:
    factory.ok(
        "fabric-roll create",
        code="R-X1",
        fabric_code="FAB-X",
        colour="black",
        shade_lot="S9",
        width_cm="150",
        gsm="200",
        length_m="100",
        supplier="Beta Mills",
        received_date="2026-01-12",
    )
    result = factory.refused("fabric inventory-value")
    assert result["verdict"] == "unpriced_present"
    assert result["unpriced_metres"] == "100.00"
    assert result["unpriced_fabric_codes"] == ["FAB-X"]
    assert result["total_value_cents"] == 300000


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
    result = factory.ok("purchase-order committed-value", key="PO-1")
    assert result["committed_value_cents"] == 0
    assert result["committed_share_pct"] == "0.00"
    assert result["verdict"] == "valued"
