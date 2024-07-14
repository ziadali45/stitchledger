"""Subcontract orders: pieces out, pieces back, payable on receipt.

Overflow processes go to outside vendors, but the pieces remain the
factory's responsibility. Receipts accumulate received and rejected
quantities against the sent total — never beyond it — status follows
the accounted share, and the payable accrues only on accepted pieces
at the agreed rate. Closing requires every sent piece accounted for.
"""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.errors import refused
from stitchledger.records import get_record
from stitchledger.specs import entity
from stitchledger.store import Session, row_int

_OPEN = ("sent", "partially_received")


def _payable(order: dict[str, object]) -> int:
    return int(str(order["received_qty"])) * int(str(order["rate_cents_per_piece"]))


def receive_subcontract(
    session: Session, order_id: int, *, received: int, rejected: int = 0, actor: str
) -> dict[str, object]:
    """Record a vendor delivery against a subcontract order.

    Received plus rejected can never exceed the quantity sent: an
    over-delivery is a counting error or another order's pieces, and
    either way it is refused before it corrupts the payable.
    """
    received_qty = v.require_range(v.parse_int(received, "received"), "received", 0, 10_000_000)
    rejected_qty = v.require_range(v.parse_int(rejected, "rejected"), "rejected", 0, 10_000_000)
    if received_qty + rejected_qty == 0:
        raise refused("empty_receipt", "a receipt must account for at least one piece")
    with session.transaction():
        order = get_record(session, entity("subcontract-order"), order_id)
        if order["status"] not in _OPEN:
            raise refused(
                "bad_transition",
                f"subcontract order is {order['status']}; receipts need an open order",
                status=order["status"],
            )
        accounted = (
            row_int(order, "received_qty")
            + row_int(order, "rejected_qty")
            + received_qty
            + rejected_qty
        )
        if accounted > row_int(order, "quantity"):
            raise refused(
                "receipt_exceeds_sent",
                f"receipt would account {accounted} of {order['quantity']} sent",
                quantity=order["quantity"],
                accounted=accounted,
            )
        status = "received" if accounted == row_int(order, "quantity") else "partially_received"
        session.update(
            "subcontract_orders",
            order_id,
            {
                "received_qty": row_int(order, "received_qty") + received_qty,
                "rejected_qty": row_int(order, "rejected_qty") + rejected_qty,
                "status": status,
            },
            actor=actor,
            action="subcontract-order.receive",
            expect={"status": str(order["status"])},
        )
        updated = get_record(session, entity("subcontract-order"), order_id)
    outstanding = (
        row_int(updated, "quantity")
        - row_int(updated, "received_qty")
        - row_int(updated, "rejected_qty")
    )
    return {
        **updated,
        "outstanding_qty": outstanding,
        "payable_cents": _payable(updated),
        "reject_rate_pct": v.percent_text(
            row_int(updated, "rejected_qty"),
            row_int(updated, "received_qty") + row_int(updated, "rejected_qty"),
        ),
        "verdict": status,
    }


def close_subcontract(session: Session, order_id: int, *, actor: str) -> dict[str, object]:
    """Close a fully accounted subcontract order for payment."""
    with session.transaction():
        order = get_record(session, entity("subcontract-order"), order_id)
        accounted = row_int(order, "received_qty") + row_int(order, "rejected_qty")
        if order["status"] != "received" or accounted != row_int(order, "quantity"):
            raise refused(
                "subcontract_unaccounted",
                f"{row_int(order, 'quantity') - accounted} pieces unaccounted on {order['code']}",
                unaccounted=row_int(order, "quantity") - accounted,
                status=order["status"],
            )
        session.update(
            "subcontract_orders",
            order_id,
            {"status": "closed"},
            actor=actor,
            action="subcontract-order.close",
            expect={"status": "received"},
        )
        closed = get_record(session, entity("subcontract-order"), order_id)
    return {**closed, "payable_cents": _payable(closed), "verdict": "closed"}


def subcontract_board(session: Session, *, as_of: str) -> dict[str, object]:
    """Open subcontract orders with outstanding pieces and payables."""
    as_of_date = v.parse_date(as_of, "as_of")
    rows = session.fetchall(
        "SELECT s.code, s.vendor, s.process, po.code AS po_code, s.quantity,"
        " s.received_qty, s.rejected_qty, s.rate_cents_per_piece, s.due_date,"
        " s.status FROM subcontract_orders s"
        " JOIN purchase_orders po ON po.id = s.po_id"
        " WHERE s.status IN ('sent','partially_received')"
        " ORDER BY s.due_date, s.code"
    )
    board: list[dict[str, object]] = []
    overdue: list[str] = []
    for row in rows:
        outstanding = (
            row_int(row, "quantity") - row_int(row, "received_qty") - row_int(row, "rejected_qty")
        )
        days_late = (as_of_date - date.fromisoformat(str(row["due_date"]))).days
        if days_late > 0:
            overdue.append(str(row["code"]))
        board.append(
            {
                "code": row["code"],
                "vendor": row["vendor"],
                "process": row["process"],
                "po_code": row["po_code"],
                "quantity": row_int(row, "quantity"),
                "received_qty": row_int(row, "received_qty"),
                "rejected_qty": row_int(row, "rejected_qty"),
                "outstanding_qty": outstanding,
                "payable_cents": _payable(dict(row)),
                "due_date": row["due_date"],
                "days_late": max(days_late, 0),
                "status": row["status"],
            }
        )
    return {
        "as_of": as_of_date.isoformat(),
        "open_orders": board,
        "overdue": overdue,
        "total_outstanding": sum(int(str(row["outstanding_qty"])) for row in board),
        "total_payable_cents": sum(int(str(row["payable_cents"])) for row in board),
        "verdict": "overdue" if overdue else "on_track" if board else "none_open",
    }
