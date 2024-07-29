"""Subcontract outcomes: receipts, rejects, payable, close, board."""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import Cli, report

from stitchledger.engine import run_calc


def subcontract(cli: Cli, code: str = "SUB-1", quantity: int = 500) -> dict:
    return cli.ok(
        "subcontract-order create",
        code=code,
        po_id="PO-1",
        vendor="PrintCo",
        process="printing",
        quantity=quantity,
        rate_cents_per_piece="0.80",
        sent_date="2026-03-01",
        due_date="2026-03-15",
    )


def test_receipts_accumulate_and_close(factory: Cli) -> None:
    subcontract(factory)
    first = factory.ok("subcontract-order receive", key="SUB-1", received=300, rejected=10)
    assert first["status"] == "partially_received"
    assert first["outstanding_qty"] == 190
    assert first["payable_cents"] == 24000
    assert first["reject_rate_pct"] == "3.23"
    refused = factory.refused("subcontract-order close", key="SUB-1")
    assert refused["error"] == "subcontract_unaccounted"
    assert refused["details"]["unaccounted"] == 190
    second = factory.ok("subcontract-order receive", key="SUB-1", received=185, rejected=5)
    assert second["status"] == "received"
    assert second["outstanding_qty"] == 0
    assert second["payable_cents"] == 38800
    closed = factory.ok("subcontract-order close", key="SUB-1")
    assert closed["status"] == "closed"
    assert closed["payable_cents"] == 38800
    refused = factory.refused("subcontract-order receive", key="SUB-1", received=1)
    assert refused["error"] == "bad_transition"


def test_over_receipt_and_empty_refused(factory: Cli) -> None:
    subcontract(factory, quantity=100)
    refused = factory.refused("subcontract-order receive", key="SUB-1", received=101)
    assert refused["error"] == "receipt_exceeds_sent"
    refused = factory.refused("subcontract-order receive", key="SUB-1", received=0, rejected=0)
    assert refused["error"] == "empty_receipt"
    shown = factory.ok("subcontract-order show", key="SUB-1")
    assert shown["received_qty"] == 0
    assert shown["status"] == "sent"
    code, _payload, _ = factory.run(
        "subcontract-order", "transition", "--key", "SUB-1", "--to", "received"
    )
    assert code == 2


def test_subcontract_board_overdue(factory: Cli) -> None:
    subcontract(factory)
    factory.ok("subcontract-order receive", key="SUB-1", received=200)
    code, board, _ = factory.run("subcontract", "board", "--as-of", "2026-03-20")
    assert code == 1
    assert board["verdict"] == "overdue"
    assert board["overdue"] == ["SUB-1"]
    assert board["total_outstanding"] == 300
    assert board["total_payable_cents"] == 16000
    assert board["open_orders"][0]["days_late"] == 5
    rows = report(factory, "subcontract-by-vendor")["rows"]
    assert rows[0]["vendor"] == "PrintCo"
    assert rows[0]["payable_cents"] == 16000
    rows = report(factory, "subcontract-open")["rows"]
    assert rows[0]["outstanding"] == 300
    assert rows[0]["days_to_due"] == -5


def test_subcontract_calculators() -> None:
    result = run_calc(
        "subcontract-vs-inhouse",
        {
            "vendor_rate_cents": 80,
            "smv_minutes": "10",
            "cost_cents_per_minute": 8,
            "efficiency_bp": 8000,
            "transport_cents_per_piece": 5,
        },
    )
    assert result["inhouse_cents_per_piece"] == Decimal("100.00")
    assert result["saving_cents_per_piece"] == Decimal("15.00")
    assert result["verdict"] == "subcontract"
    rejects = run_calc(
        "vendor-reject-cost",
        {"sent": 1000, "rejected": 50, "rate_cents_per_piece": 80, "fabric_cents_per_piece": 200},
    )
    assert rejects["accepted"] == 950
    assert rejects["effective_cents_per_accepted"] == Decimal("90.53")
    assert rejects["verdict"] == "acceptable"
