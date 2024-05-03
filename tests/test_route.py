"""Finishing route conformance and rework loop outcomes."""

from __future__ import annotations

from tests.conftest import Cli


def finish(factory: Cli, code: str, process: str, quantity: int, defects: int = 0) -> None:
    factory.ok(
        "finishing-entry create",
        code=code,
        po_id="PO-1",
        process=process,
        quantity=quantity,
        defects=defects,
        entry_date="2026-03-25",
    )
    factory.ok("finishing-entry transition", key=code, to="done")


def test_route_not_started_declares_knit_route(factory: Cli) -> None:
    result = factory.ok("purchase-order finishing-route", key="PO-1")
    assert result["category"] == "knit_top"
    assert result["route"] == ["wash", "iron", "fold", "tag", "pack"]
    assert result["verdict"] == "not_started"
    assert [step["done"] for step in result["steps"]] == [0, 0, 0, 0, 0]
    assert result["violations"] == []


def test_route_in_progress(factory: Cli) -> None:
    finish(factory, "FIN-1", "wash", 1000)
    finish(factory, "FIN-2", "iron", 600)
    result = factory.ok("purchase-order finishing-route", key="PO-1")
    assert result["verdict"] == "in_progress"
    steps = {step["process"]: step for step in result["steps"]}
    assert steps["wash"]["complete"] is True
    assert steps["iron"]["complete_pct"] == "60.00"
    assert steps["pack"]["done"] == 0


def test_route_out_of_sequence_named(factory: Cli) -> None:
    finish(factory, "FIN-1", "wash", 1000)
    finish(factory, "FIN-2", "iron", 500)
    finish(factory, "FIN-3", "fold", 500)
    finish(factory, "FIN-4", "tag", 500)
    finish(factory, "FIN-5", "pack", 800)
    result = factory.refused("purchase-order finishing-route", key="PO-1")
    assert result["verdict"] == "out_of_sequence"
    assert result["violations"] == [
        {
            "process": "pack",
            "done": 800,
            "previous_process": "tag",
            "previous_done": 500,
            "excess": 300,
        }
    ]


def test_route_complete_and_off_route(factory: Cli) -> None:
    for index, process in enumerate(["wash", "iron", "fold", "tag", "pack"], start=1):
        finish(factory, f"FIN-{index}", process, 1000)
    finish(factory, "FIN-9", "press", 100)
    result = factory.ok("purchase-order finishing-route", key="PO-1")
    assert result["verdict"] == "route_complete"
    assert result["off_route_processes"] == ["press"]
    assert all(step["complete"] for step in result["steps"])


def test_finishing_rework_rate_normal(factory: Cli) -> None:
    finish(factory, "FIN-1", "wash", 900)
    factory.ok(
        "finishing-entry create",
        code="FIN-2",
        po_id="PO-1",
        process="wash",
        quantity=100,
        defects=5,
        entry_date="2026-03-25",
    )
    factory.ok("finishing-entry transition", key="FIN-2", to="rework")
    finish(factory, "FIN-3", "iron", 1000)
    result = factory.ok("purchase-order finishing-rework", key="PO-1")
    assert result["verdict"] == "normal"
    assert result["work_pieces"] == 2000
    assert result["rework_pieces"] == 100
    assert result["rework_rate_pct"] == "5.00"
    wash = next(row for row in result["by_process"] if row["process"] == "wash")
    assert wash["rework_rate_pct"] == "10.00"
    assert wash["defects"] == 5


def test_finishing_rework_high_and_none(factory: Cli) -> None:
    empty = factory.ok("purchase-order finishing-rework", key="PO-1")
    assert empty["verdict"] == "no_finishing"
    finish(factory, "FIN-1", "wash", 800)
    factory.ok(
        "finishing-entry create",
        code="FIN-2",
        po_id="PO-1",
        process="pack",
        quantity=200,
        entry_date="2026-03-25",
    )
    factory.ok("finishing-entry transition", key="FIN-2", to="rework")
    result = factory.refused("purchase-order finishing-rework", key="PO-1")
    assert result["verdict"] == "high_rework"
    assert result["rework_rate_pct"] == "20.00"
