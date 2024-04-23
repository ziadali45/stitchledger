"""Shipment readiness, required output and the open-order board."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, close, make_bundle, open_final, pack


def produce(factory: Cli, produced: int, entry_date: str = "2026-03-20", hour: int = 9) -> None:
    factory.ok(
        "production-entry create",
        line_id="L-1",
        po_id="PO-1",
        entry_date=entry_date,
        hour=hour,
        produced=produced,
        defects=0,
        operators_present=25,
    )


def test_readiness_names_every_blocker(factory: Cli) -> None:
    result = factory.ok("purchase-order readiness", key="PO-1", as_of="2026-03-01")
    assert result["verdict"] == "on_track"
    assert result["quantity"] == 1000
    assert result["final_inspection"] == "none"
    assert result["blockers"] == [
        "cut short by 1000",
        "sewn short by 1000",
        "packed short by 1000",
        "cartoned short by 1000",
        "final inspection none",
    ]
    assert [stage["pct"] for stage in result["stages"]] == ["0.00"] * 5


def test_readiness_at_risk_inside_five_business_days(factory: Cli) -> None:
    result = factory.refused("purchase-order readiness", key="PO-1", as_of="2026-03-30")
    assert result["verdict"] == "at_risk"
    assert result["business_days_to_ship"] == 2


def test_readiness_overdue_after_ship_date(factory: Cli) -> None:
    result = factory.refused("purchase-order readiness", key="PO-1", as_of="2026-04-02")
    assert result["verdict"] == "overdue"
    assert result["business_days_to_ship"] == -1


def test_readiness_ready_when_chain_complete(factory: Cli) -> None:
    make_bundle(factory, quantity=1000)
    produce(factory, 1000)
    factory.ok(
        "finishing-entry create",
        code="FIN-1",
        po_id="PO-1",
        process="pack",
        quantity=1000,
        entry_date="2026-03-27",
    )
    factory.ok("finishing-entry transition", key="FIN-1", to="done")
    pack(factory)
    accept_final(factory)
    result = factory.ok("purchase-order readiness", key="PO-1", as_of="2026-03-30")
    assert result["verdict"] == "ready"
    assert result["blockers"] == []
    assert result["final_inspection"] == "accept"
    stages = {stage["stage"]: stage for stage in result["stages"]}
    assert stages["cartoned"]["pct"] == "100.00"
    assert stages["shipped"]["done"] == 0


def test_readiness_rejected_final_blocks(factory: Cli) -> None:
    make_bundle(factory, quantity=1000)
    produce(factory, 1000)
    pack(factory)
    open_final(factory, "INS-R")
    close(factory, "INS-R", 20)
    result = factory.ok("purchase-order readiness", key="PO-1", as_of="2026-03-01")
    assert result["final_inspection"] == "reject"
    assert "final inspection reject" in result["blockers"]
    assert result["verdict"] == "on_track"


def test_required_output_tight_against_capacity(factory: Cli) -> None:
    result = factory.ok("purchase-order required-output", key="PO-1", as_of="2026-03-25")
    assert result["remaining"] == 1000
    assert result["business_days_left"] == 5
    assert result["required_per_day"] == 200
    assert result["demonstrated_per_day"] == "0.00"
    # 25 operators x 480 minutes x 80% / 12.5 SMV.
    assert result["capacity_per_day"] == "768.00"
    assert result["verdict"] == "tight"


def test_required_output_feasible_at_demonstrated_rate(factory: Cli) -> None:
    produce(factory, 400, entry_date="2026-03-19")
    produce(factory, 400, entry_date="2026-03-20")
    result = factory.ok("purchase-order required-output", key="PO-1", as_of="2026-03-30")
    assert result["produced"] == 800
    assert result["remaining"] == 200
    assert result["required_per_day"] == 100
    assert result["demonstrated_per_day"] == "400.00"
    assert result["verdict"] == "feasible"


def test_required_output_infeasible_and_overdue(factory: Cli) -> None:
    result = factory.refused(
        "purchase-order required-output", key="PO-1", as_of="2026-03-25", efficiency_bp=100
    )
    assert result["verdict"] == "infeasible"
    assert result["capacity_per_day"] == "9.60"
    overdue = factory.refused("purchase-order required-output", key="PO-1", as_of="2026-04-02")
    assert overdue["verdict"] == "overdue"
    assert overdue["business_days_left"] == 0
    assert overdue["required_per_day"] == 1000


def test_required_output_complete(factory: Cli) -> None:
    produce(factory, 1000)
    result = factory.ok("purchase-order required-output", key="PO-1", as_of="2026-03-30")
    assert result["remaining"] == 0
    assert result["required_per_day"] == 0
    assert result["verdict"] == "complete"


def test_order_board_sorted_with_stage_pcts(factory: Cli) -> None:
    make_bundle(factory, quantity=500)
    produce(factory, 250)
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
    board = factory.refused("planning order-board", as_of="2026-03-20")
    assert board["open_orders"] == 2
    assert board["overdue_orders"] == 1
    assert board["verdict"] == "overdue_orders"
    assert [row["purchase_order"] for row in board["rows"]] == ["PO-2", "PO-1"]
    po1 = board["rows"][1]
    assert po1["cut_pct"] == "50.00"
    assert po1["sewn_pct"] == "25.00"
    assert po1["packed_pct"] == "0.00"


def test_order_board_limit_validated(factory: Cli) -> None:
    refused = factory.refused("planning order-board", as_of="2026-03-20", limit=0, expect=2)
    assert refused["error"] == "out_of_range"


def test_readiness_text_rendering(factory: Cli) -> None:
    code, text, _ = factory.text("purchase-order readiness", key="PO-1", as_of="2026-03-01")
    assert code == 0
    assert "PO-1" in text
    assert "on_track" in text
