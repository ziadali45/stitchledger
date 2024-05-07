"""WIP valuation and stage-board outcomes."""

from __future__ import annotations

from tests.conftest import Cli, make_bundle


def bundle(factory: Cli, code: str, quantity: int, moves: int = 0) -> None:
    factory.ok(
        "bundle create", code=code, cut_plan_id="CP-1", colour="navy", size="M", quantity=quantity
    )
    for stage in ("sewing", "finishing", "packing")[:moves]:
        factory.ok("bundle move", key=code, to_stage=stage)


def seed(factory: Cli) -> None:
    make_bundle(factory, quantity=400)
    bundle(factory, "BND-2", 300, moves=1)
    bundle(factory, "BND-3", 200, moves=2)


def test_wip_value_by_stage(factory: Cli) -> None:
    seed(factory)
    result = factory.ok("purchase-order wip-value", key="PO-1")
    assert result["verdict"] == "valued"
    assert result["bundled_pieces"] == 900
    assert result["bundled_pct"] == "90.00"
    assert result["order_value_cents"] == 625000
    # 400x625x25% + 300x625x60% + 200x625x85%.
    assert result["wip_value_cents"] == 281250
    assert result["wip_share_pct"] == "45.00"
    by_stage = {row["stage"]: row for row in result["by_stage"]}
    assert by_stage["cut"]["value_cents"] == 62500
    assert by_stage["sewing"]["value_cents"] == 112500
    assert by_stage["finishing"]["value_cents"] == 106250
    assert by_stage["packing"]["pieces"] == 0
    assert by_stage["shipped"]["pieces"] == 0


def test_wip_value_empty_and_rework(factory: Cli) -> None:
    empty = factory.ok("purchase-order wip-value", key="PO-1")
    assert empty["wip_value_cents"] == 0
    assert empty["bundled_pct"] == "0.00"
    seed(factory)
    factory.ok("bundle transition", key="BND-1", to="rework")
    result = factory.refused("purchase-order wip-value", key="PO-1")
    assert result["verdict"] == "rework_present"
    assert result["rework_pieces"] == 400


def test_wip_board_pivots_stages(factory: Cli) -> None:
    seed(factory)
    factory.ok(
        "purchase-order create",
        code="PO-2",
        buyer_id="B-01",
        style_id="ST-100",
        quantity=500,
        unit_price_cents="6.25",
        order_date="2026-02-01",
        ship_date="2026-03-15",
    )
    board = factory.ok("planning wip-board")
    assert board["open_orders"] == 2
    assert [row["purchase_order"] for row in board["rows"]] == ["PO-2", "PO-1"]
    po1 = board["rows"][1]
    assert po1["cut_pieces"] == 400
    assert po1["sewing_pieces"] == 300
    assert po1["finishing_pieces"] == 200
    assert po1["packing_pieces"] == 0
    assert po1["bundled_pct"] == "90.00"
    assert board["rows"][0]["bundled_pieces"] == 0
