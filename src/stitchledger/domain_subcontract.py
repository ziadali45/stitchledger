"""Subcontract orders: pieces out, pieces back, payable on receipt.

Overflow processes go to outside vendors, but the pieces remain the
factory's responsibility. Receipts accumulate received and rejected
quantities against the sent total — never beyond it — status follows
the accounted share, and the payable accrues only on accepted pieces
at the agreed rate. Closing requires every sent piece accounted for.
"""

from __future__ import annotations

from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.errors import bad_transition, refuse
from stitchledger.records import fetch_record
from stitchledger.render import Payload, verdict_payload
from stitchledger.store import Session, row_int

_OPEN = ("sent", "partially_received")


def _payable(order: dict[str, object]) -> int:
    return int(str(order["received_qty"])) * int(str(order["rate_cents_per_piece"]))


def receive_subcontract(
    session: Session, order_id: int, *, received: int, rejected: int = 0, actor: str
) -> Payload:
    """Record a vendor delivery against a subcontract order.

    Received plus rejected can never exceed the quantity sent: an
    over-delivery is a counting error or another order's pieces, and
    either way it is refused before it corrupts the payable.
    """
    received_qty = v.int_range(received, "received", 0, 10_000_000)
    rejected_qty = v.int_range(rejected, "rejected", 0, 10_000_000)
    if received_qty + rejected_qty == 0:
        refuse("empty_receipt", "a receipt must account for at least one piece")
    with session.transaction():
        order = fetch_record(session, "subcontract-order", order_id)
        if order["status"] not in _OPEN:
            raise bad_transition(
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
            refuse(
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
            action="subcontract-order.receive",
            expect={"status": str(order["status"])},
        )
        updated = fetch_record(session, "subcontract-order", order_id)
    outstanding = (
        row_int(updated, "quantity")
        - row_int(updated, "received_qty")
        - row_int(updated, "rejected_qty")
    )
    return verdict_payload(
        status,
        **updated,
        outstanding_qty=outstanding,
        payable_cents=_payable(updated),
        reject_rate_pct=v.percent_text(
            row_int(updated, "rejected_qty"),
            row_int(updated, "received_qty") + row_int(updated, "rejected_qty"),
        ),
    )


def close_subcontract(session: Session, order_id: int, *, actor: str) -> Payload:
    """Close a fully accounted subcontract order for payment."""
    with session.transaction():
        order = fetch_record(session, "subcontract-order", order_id)
        accounted = row_int(order, "received_qty") + row_int(order, "rejected_qty")
        if order["status"] != "received" or accounted != row_int(order, "quantity"):
            refuse(
                "subcontract_unaccounted",
                f"{row_int(order, 'quantity') - accounted} pieces unaccounted on {order['code']}",
                unaccounted=row_int(order, "quantity") - accounted,
                status=order["status"],
            )
        session.transition(
            "subcontract_orders",
            order_id,
            "closed",
            action="subcontract-order.close",
            expect_status="received",
        )
        closed = fetch_record(session, "subcontract-order", order_id)
    return verdict_payload("closed", **closed, payable_cents=_payable(closed))


subcontract_board = board_row(
    "subcontract_board",
    "SELECT s.code, s.vendor, s.process, po.code AS po_code, s.quantity,"
    " s.received_qty, s.rejected_qty, s.rate_cents_per_piece, s.due_date,"
    " s.status FROM subcontract_orders s"
    " JOIN purchase_orders po ON po.id = s.po_id"
    " WHERE s.status IN ('sent','partially_received')"
    " ORDER BY s.due_date, s.code",
    "code; vendor; process; po_code; quantity; received_qty; rejected_qty;"
    " outstanding_qty=quantity - received_qty - rejected_qty;"
    " payable_cents=received_qty * rate_cents_per_piece; due_date;"
    " days_late=max(days_since(due_date), 0); status",
    "'overdue' if any(e['days_late'] > 0 for e in entries)"
    " else 'on_track' if entries else 'none_open'",
    "overdue=[e['code'] for e in entries if e['days_late'] > 0];"
    " total_outstanding=total('outstanding_qty');"
    " total_payable_cents=total('payable_cents')",
    doc="Open subcontract orders with outstanding pieces and payables.",
)
