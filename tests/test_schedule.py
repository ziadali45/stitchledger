"""Shipment readiness, required output and the open-order board."""

from __future__ import annotations

from tests.conftest import (
    Cli,
    accept_final,
    close,
    make_bundle,
    open_final,
    pack,
    produce,
    second_order,
)


def test_readiness_names_every_blocker(factory: Cli) -> None:
    readiness_names_result = factory.ok("purchase-order readiness", key="PO-1", as_of="2026-03-01")
    assert readiness_names_result["verdict"] == "on_track"
    assert readiness_names_result["quantity"] == 1000
    assert readiness_names_result["final_inspection"] == "none"
    assert readiness_names_result["blockers"] == [
        "cut short by 1000",
        "sewn short by 1000",
        "packed short by 1000",
        "cartoned short by 1000",
        "final inspection none",
    ]
    assert [stage["pct"] for stage in readiness_names_result["stages"]] == ["0.00"] * 5


def test_readiness_at_risk_inside_five_business_days(factory: Cli) -> None:
    readiness_at_result = factory.refused(
        "purchase-order readiness", key="PO-1", as_of="2026-03-30"
    )
    assert readiness_at_result["verdict"] == "at_risk"
    assert readiness_at_result["business_days_to_ship"] == 2


def test_readiness_overdue_after_ship_date(factory: Cli) -> None:
    readiness_overdue_result = factory.refused(
        "purchase-order readiness", key="PO-1", as_of="2026-04-02"
    )
    assert readiness_overdue_result["verdict"] == "overdue"
    assert readiness_overdue_result["business_days_to_ship"] == -1


def test_readiness_ready_when_chain_complete(factory: Cli) -> None:
    make_bundle(factory, quantity=1000)
    produce(factory, 1000)
    factory.create(
        "finishing-entry", code="FIN-1", process="pack", quantity=1000, entry_date="2026-03-27"
    )
    factory.ok("finishing-entry transition", key="FIN-1", to="done")
    pack(factory)
    accept_final(factory)
    readiness_ready_result = factory.ok("purchase-order readiness", key="PO-1", as_of="2026-03-30")
    assert readiness_ready_result["verdict"] == "ready"
    assert readiness_ready_result["blockers"] == []
    assert readiness_ready_result["final_inspection"] == "accept"
    stages = {stage["stage"]: stage for stage in readiness_ready_result["stages"]}
    assert stages["cartoned"]["pct"] == "100.00"
    assert stages["shipped"]["done"] == 0


def test_readiness_rejected_final_blocks(factory: Cli) -> None:
    make_bundle(factory, quantity=1000)
    produce(factory, 1000)
    pack(factory)
    open_final(factory, "INS-R")
    close(factory, "INS-R", 20)
    readiness_rejected_result = factory.ok(
        "purchase-order readiness", key="PO-1", as_of="2026-03-01"
    )
    assert readiness_rejected_result["final_inspection"] == "reject"
    assert "final inspection reject" in readiness_rejected_result["blockers"]
    assert readiness_rejected_result["verdict"] == "on_track"


def test_required_output_tight_against_capacity(factory: Cli) -> None:
    required_output_result = factory.ok(
        "purchase-order required-output", key="PO-1", as_of="2026-03-25"
    )
    assert required_output_result["remaining"] == 1000
    assert required_output_result["business_days_left"] == 5
    assert required_output_result["required_per_day"] == 200
    assert required_output_result["demonstrated_per_day"] == "0.00"
    # 25 operators x 480 minutes x 80% / 12.5 SMV.
    assert required_output_result["capacity_per_day"] == "768.00"
    assert required_output_result["verdict"] == "tight"


def test_required_output_feasible_at_demonstrated_rate(factory: Cli) -> None:
    produce(factory, 400, entry_date="2026-03-19")
    produce(factory, 400, entry_date="2026-03-20")
    required_output_result = factory.ok(
        "purchase-order required-output", key="PO-1", as_of="2026-03-30"
    )
    assert required_output_result["produced"] == 800
    assert required_output_result["remaining"] == 200
    assert required_output_result["required_per_day"] == 100
    assert required_output_result["demonstrated_per_day"] == "400.00"
    assert required_output_result["verdict"] == "feasible"


def test_required_output_infeasible_and_overdue(factory: Cli) -> None:
    required_output_result = factory.refused(
        "purchase-order required-output", key="PO-1", as_of="2026-03-25", efficiency_bp=100
    )
    assert required_output_result["verdict"] == "infeasible"
    assert required_output_result["capacity_per_day"] == "9.60"
    overdue = factory.refused("purchase-order required-output", key="PO-1", as_of="2026-04-02")
    assert overdue["verdict"] == "overdue"
    assert overdue["business_days_left"] == 0
    assert overdue["required_per_day"] == 1000


def test_required_output_complete(factory: Cli) -> None:
    produce(factory, 1000)
    required_output_result = factory.ok(
        "purchase-order required-output", key="PO-1", as_of="2026-03-30"
    )
    assert required_output_result["remaining"] == 0
    assert required_output_result["required_per_day"] == 0
    assert required_output_result["verdict"] == "complete"


def test_order_board_sorted_with_stage_pcts(factory: Cli) -> None:
    make_bundle(factory, quantity=500)
    produce(factory, 250)
    second_order(factory, ship_date="2026-03-15", order_date="2026-02-01")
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
    order_board_refused = factory.refused(
        "planning order-board", as_of="2026-03-20", limit=0, expect=2
    )
    assert order_board_refused["error"] == "out_of_range"


def test_readiness_text_rendering(factory: Cli) -> None:
    readiness_text_code, text, _ = factory.text(
        "purchase-order readiness", key="PO-1", as_of="2026-03-01"
    )
    assert readiness_text_code == 0
    assert "PO-1" in text
    assert "on_track" in text
