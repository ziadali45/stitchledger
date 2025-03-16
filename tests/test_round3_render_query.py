"""Round-3 boards render as text and stay set-based as rows grow."""

from __future__ import annotations

from datetime import date

from tests.conftest import Cli

from stitchledger.domain_amendments import amendment_impact
from stitchledger.domain_maintenance import machine_board
from stitchledger.domain_scheduling import schedule_board
from stitchledger.render import wrap_board_result
from stitchledger.store import Session


def test_boards_render_text(factory: Cli) -> None:
    factory.machine(code="M-1")
    boards_render_code, text, _ = factory.text("machine board", as_of="2026-03-20")
    assert boards_render_code == 0
    assert "M-1" in text
    assert "covered" in text
    boards_render_code, text, _ = factory.text("schedule board", as_of="2026-04-05")
    assert boards_render_code == 1
    assert "PO-1" in text
    assert "unbooked_late" in text
    boards_render_code, text, _ = factory.text("certification board", as_of="2026-03-20")
    assert boards_render_code == 0
    assert "covered" in text
    boards_render_code, text, _ = factory.text("health")
    assert boards_render_code == 0
    assert "schema_version" in text
    boards_render_code, text, _ = factory.text("metrics")
    assert boards_render_code == 0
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
        factory.machine(code=f"M-{index}", name=f"Machine {index}")
        factory.order_amendment(code=f"AMD-{index}", new_quantity=1001 + index)
    machine_queries = _count_queries(factory, lambda s: machine_board(s, as_of="2026-03-20"))
    assert machine_queries <= 3
    order = factory.ok("purchase-order show", key="PO-1")
    impact_queries = _count_queries(factory, lambda s: amendment_impact(s, int(order["id"])))
    assert impact_queries <= 3
    board_queries = _count_queries(factory, lambda s: schedule_board(s, as_of=date(2026, 3, 20)))
    assert board_queries <= 3


def test_dated_payload_envelope_puts_as_of_first() -> None:
    from datetime import date

    from stitchledger.render import dated_payload

    envelope = dated_payload(date(2026, 3, 25), open_orders=3, verdict="audit_ready")
    assert list(envelope) == ["as_of", "open_orders", "verdict"]
    assert envelope["as_of"] == "2026-03-25"
    assert envelope["open_orders"] == 3


def test_wrap_board_result_wraps_verdict_pairs() -> None:
    wrapped = wrap_board_result(("overdue", {"rows": [], "count": 2}))
    assert wrapped == {"rows": [], "count": 2, "verdict": "overdue"}
    plain = {"verdict": "steady", "count": 0}
    assert wrap_board_result(plain) is plain


def test_wrap_board_result_wraps_dated_boards() -> None:
    wrapped = wrap_board_result((date(2026, 3, 20), [{"code": "A"}], "overdue", {"count": 1}))
    assert wrapped == {
        "as_of": "2026-03-20",
        "rows": [{"code": "A"}],
        "count": 1,
        "verdict": "overdue",
    }
