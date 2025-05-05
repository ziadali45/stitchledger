"""Buyer collections board: billed, collected and overdue by buyer.

Invoice ageing buckets the whole ledger; collections names which
buyer the cash is waiting on. Collection share and overdue count
per buyer decide whether credit control chases terms or a name.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int, row_text


def buyer_collections_board(session: Session, *, as_of: date) -> BoardResult:
    """Billed, paid and overdue invoice value grouped by buyer.

    Void invoices never billed the buyer and stay out; every other
    invoice counts at face value, with the unpaid remainder of a
    past-due invoice stated as overdue rather than merely open.
    """
    collection_rows = session.fetchall(
        "SELECT b.code AS buyer, COUNT(*) AS invoices,"
        " SUM(i.amount_cents) AS billed_cents,"
        " SUM(i.paid_cents) AS paid_cents,"
        " SUM(CASE WHEN i.due_date < ? AND i.paid_cents < i.amount_cents"
        "     THEN i.amount_cents - i.paid_cents ELSE 0 END) AS overdue_cents,"
        " SUM(CASE WHEN i.due_date < ? AND i.paid_cents < i.amount_cents"
        "     THEN 1 ELSE 0 END) AS overdue_invoices"
        " FROM invoices i JOIN buyers b ON b.id = i.buyer_id"
        " WHERE i.status <> 'void'"
        " GROUP BY b.code ORDER BY b.code",
        (as_of.isoformat(), as_of.isoformat()),
    )
    collection_entries: list[Payload] = []
    total_billed = 0
    total_paid = 0
    total_overdue = 0
    for collection_row in collection_rows:
        billed_cents = row_int(collection_row, "billed_cents")
        paid_cents = row_int(collection_row, "paid_cents")
        overdue_cents = row_int(collection_row, "overdue_cents")
        total_billed += billed_cents
        total_paid += paid_cents
        total_overdue += overdue_cents
        collection_entries.append(
            {
                "buyer": row_text(collection_row, "buyer"),
                "invoices": row_int(collection_row, "invoices"),
                "billed_cents": billed_cents,
                "paid_cents": paid_cents,
                "outstanding_cents": billed_cents - paid_cents,
                "collection_pct": v.quantize(Decimal(paid_cents) * 100 / billed_cents)
                if billed_cents
                else None,
                "overdue_cents": overdue_cents,
                "overdue_invoices": row_int(collection_row, "overdue_invoices"),
                "state": "overdue" if overdue_cents else "collecting",
            }
        )
    return (
        as_of,
        collection_entries,
        ("collections_overdue" if total_overdue else "collections_current"),
        {
            "buyers": len(collection_entries),
            "billed_cents": total_billed,
            "paid_cents": total_paid,
            "outstanding_cents": total_billed - total_paid,
            "overdue_cents": total_overdue,
        },
    )
