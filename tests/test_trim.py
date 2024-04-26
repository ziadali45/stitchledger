"""Trim allocation queue, order position and reorder outcomes."""

from __future__ import annotations

from tests.conftest import Cli


def stock(factory: Cli, quantity: int, code: str = "TRM-1") -> None:
    factory.ok(
        "trim-stock create",
        code=code,
        item_code="LBL-1",
        description="Care labels",
        quantity=quantity,
        unit="piece",
        unit_cost_cents="0.10",
    )


def second_order(factory: Cli) -> None:
    factory.ok(
        "purchase-order create",
        code="PO-2",
        buyer_id="B-01",
        style_id="ST-100",
        quantity=500,
        unit_price_cents="6.25",
        order_date="2026-02-15",
        ship_date="2026-04-15",
    )


def test_trim_queue_uncovered_without_stock(factory: Cli) -> None:
    result = factory.refused("fabric trim-queue", item_code="LBL-1")
    assert result["verdict"] == "shortage"
    assert result["stock"] == 0
    assert result["total_required"] == 1000
    assert result["rows"] == [
        {
            "purchase_order": "PO-1",
            "ship_date": "2026-04-01",
            "required": 1000,
            "unit": "piece",
            "unit_cost_cents": 10,
            "allocated": 0,
            "shortfall": 1000,
            "state": "uncovered",
        }
    ]


def test_trim_queue_allocates_by_ship_date(factory: Cli) -> None:
    stock(factory, 600)
    second_order(factory)
    result = factory.refused("fabric trim-queue", item_code="LBL-1")
    assert result["total_required"] == 1500
    assert result["total_shortfall"] == 900
    first, second = result["rows"]
    assert (first["purchase_order"], first["allocated"], first["state"]) == ("PO-1", 600, "partial")
    assert (second["purchase_order"], second["allocated"], second["state"]) == (
        "PO-2",
        0,
        "uncovered",
    )


def test_trim_queue_covered_and_unknown_item(factory: Cli) -> None:
    stock(factory, 1500)
    second_order(factory)
    result = factory.ok("fabric trim-queue", item_code="LBL-1")
    assert result["verdict"] == "covered"
    assert result["total_shortfall"] == 0
    refused = factory.refused("fabric trim-queue", item_code="NOPE-1")
    assert refused["error"] == "unknown_trim_item"


def test_order_trim_position(factory: Cli) -> None:
    stock(factory, 600)
    second_order(factory)
    first = factory.refused("purchase-order trim-position", key="PO-1")
    assert first["items"][0]["orders_ahead"] == 0
    assert first["items"][0]["allocated"] == 600
    assert first["total_shortfall"] == 400
    second = factory.refused("purchase-order trim-position", key="PO-2")
    assert second["items"][0]["orders_ahead"] == 1
    assert second["items"][0]["required"] == 500
    assert second["items"][0]["state"] == "uncovered"


def test_trim_reorder_priced(factory: Cli) -> None:
    stock(factory, 600)
    second_order(factory)
    result = factory.refused("fabric trim-reorder")
    assert result["verdict"] == "reorder_needed"
    assert result["items_to_reorder"] == 1
    assert result["estimated_total_cents"] == 9000
    row = result["rows"][0]
    assert row["item_code"] == "LBL-1"
    assert row["open_demand"] == 1500
    assert row["suggested_order_qty"] == 900
    assert row["orders_affected"] == 2


def test_trim_reorder_covered(factory: Cli) -> None:
    stock(factory, 2000)
    result = factory.ok("fabric trim-reorder")
    assert result["verdict"] == "stock_covers_demand"
    assert result["rows"] == []


def test_trim_requirement_ceils_with_wastage(factory: Cli) -> None:
    factory.ok(
        "bom-line create",
        style_id="ST-100",
        item_kind="trim",
        item_code="BTN-1",
        description="Buttons",
        consumption="0.333",
        unit="piece",
        wastage_bp=1000,
        unit_cost_cents="0.05",
    )
    result = factory.refused("fabric trim-queue", item_code="BTN-1")
    # ceil(1000 x 0.333 x 1.10) = ceil(366.3).
    assert result["rows"][0]["required"] == 367
