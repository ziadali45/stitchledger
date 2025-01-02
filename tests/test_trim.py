"""Trim allocation queue, order position and reorder outcomes."""

from __future__ import annotations

from tests.conftest import Cli, second_order, trim_stock


def test_trim_queue_uncovered_without_stock(factory: Cli) -> None:
    trim_queue_result = factory.refused("fabric trim-queue", item_code="LBL-1")
    assert trim_queue_result["verdict"] == "shortage"
    assert trim_queue_result["stock"] == 0
    assert trim_queue_result["total_required"] == 1000
    assert trim_queue_result["rows"] == [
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
    trim_stock(factory, 600)
    second_order(factory)
    trim_queue_result = factory.refused("fabric trim-queue", item_code="LBL-1")
    assert trim_queue_result["total_required"] == 1500
    assert trim_queue_result["total_shortfall"] == 900
    first, second = trim_queue_result["rows"]
    assert (first["purchase_order"], first["allocated"], first["state"]) == ("PO-1", 600, "partial")
    assert (second["purchase_order"], second["allocated"], second["state"]) == (
        "PO-2",
        0,
        "uncovered",
    )


def test_trim_queue_covered_and_unknown_item(factory: Cli) -> None:
    trim_stock(factory, 1500)
    second_order(factory)
    trim_queue_result = factory.ok("fabric trim-queue", item_code="LBL-1")
    assert trim_queue_result["verdict"] == "covered"
    assert trim_queue_result["total_shortfall"] == 0
    factory.refused("fabric trim-queue", item_code="NOPE-1", error="unknown_trim_item")


def test_order_trim_position(factory: Cli) -> None:
    trim_stock(factory, 600)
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
    trim_stock(factory, 600)
    second_order(factory)
    trim_reorder_result = factory.refused("fabric trim-reorder")
    assert trim_reorder_result["verdict"] == "reorder_needed"
    assert trim_reorder_result["items_to_reorder"] == 1
    assert trim_reorder_result["estimated_total_cents"] == 9000
    trim_reorder_row = trim_reorder_result["rows"][0]
    assert trim_reorder_row["item_code"] == "LBL-1"
    assert trim_reorder_row["open_demand"] == 1500
    assert trim_reorder_row["suggested_order_qty"] == 900
    assert trim_reorder_row["orders_affected"] == 2


def test_trim_reorder_covered(factory: Cli) -> None:
    trim_stock(factory, 2000)
    trim_reorder_result = factory.ok("fabric trim-reorder")
    assert trim_reorder_result["verdict"] == "stock_covers_demand"
    assert trim_reorder_result["rows"] == []


def test_trim_requirement_ceils_with_wastage(factory: Cli) -> None:
    factory.create(
        "bom-line",
        item_kind="trim",
        item_code="BTN-1",
        description="Buttons",
        consumption="0.333",
        unit="piece",
        wastage_bp=1000,
        unit_cost_cents="0.05",
    )
    trim_requirement_result = factory.refused("fabric trim-queue", item_code="BTN-1")
    # ceil(1000 x 0.333 x 1.10) = ceil(366.3).
    assert trim_requirement_result["rows"][0]["required"] == 367
