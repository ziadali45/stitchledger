"""Round-3 boards render as text and stay set-based as rows grow."""

from __future__ import annotations

from datetime import date

from tests.conftest import Cli

from stitchledger.domain_amendments import amendment_impact
from stitchledger.domain_maintenance import machine_board
from stitchledger.domain_scheduling import schedule_board
from stitchledger.store import Session


def test_boards_render_text(factory: Cli) -> None:
    factory.ok(
        "machine create",
        code="M-1",
        name="Sewing machine 1",
        kind="sewing",
        line_id="L-1",
        installed_date="2026-01-01",
    )
    code, text, _ = factory.text("machine board", as_of="2026-03-20")
    assert code == 0
    assert "M-1" in text
    assert "covered" in text
    code, text, _ = factory.text("schedule board", as_of="2026-04-05")
    assert code == 1
    assert "PO-1" in text
    assert "unbooked_late" in text
    code, text, _ = factory.text("certification board", as_of="2026-03-20")
    assert code == 0
    assert "covered" in text
    code, text, _ = factory.text("health")
    assert code == 0
    assert "schema_version" in text
    code, text, _ = factory.text("metrics")
    assert code == 0
    assert "stitchledger_schema_version" in text


def _count_queries(factory: Cli, call: object) -> int:
    statements: list[str] = []
    with Session.connect(factory.db_path) as session:
        session._conn.set_trace_callback(statements.append)
        try:
            call(session)  # type: ignore[operator]
        finally:
            session._conn.set_trace_callback(None)
    return len([s for s in statements if s.strip().upper().startswith("SELECT")])


def test_board_query_counts_do_not_grow_with_rows(factory: Cli) -> None:
    for index in range(12):
        factory.ok(
            "machine create",
            code=f"M-{index}",
            name=f"Machine {index}",
            kind="sewing",
            line_id="L-1",
            installed_date="2026-01-01",
        )
        factory.ok(
            "order-amendment create",
            code=f"AMD-{index}",
            po_id="PO-1",
            kind="quantity",
            new_quantity=1001 + index,
        )
    machine_queries = _count_queries(factory, lambda s: machine_board(s, as_of="2026-03-20"))
    assert machine_queries <= 3
    order = factory.ok("purchase-order show", key="PO-1")
    impact_queries = _count_queries(factory, lambda s: amendment_impact(s, int(order["id"])))
    assert impact_queries <= 3
    board_queries = _count_queries(factory, lambda s: schedule_board(s, as_of=date(2026, 3, 20)))
    assert board_queries <= 3
