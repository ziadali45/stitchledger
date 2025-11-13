"""Buyer collections board: billed, collected and overdue by buyer.

Invoice ageing buckets the whole ledger; collections names which
buyer the cash is waiting on. Collection share and overdue count
per buyer decide whether credit control chases terms or a name.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import declared_board
from stitchledger.render import BoardResult
from stitchledger.store import Session


def buyer_collections_board(session: Session, *, as_of: date) -> BoardResult:
    """Billed, paid and overdue invoice value grouped by buyer.

    Void invoices never billed the buyer and stay out; every other
    invoice counts at face value, with the unpaid remainder of a
    past-due invoice stated as overdue rather than merely open.
    """
    return declared_board(
        session,
        as_of,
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
        "buyer=buyer; invoices=invoices; billed_cents=billed_cents;"
        " paid_cents=paid_cents; outstanding_cents=billed_cents - paid_cents;"
        " collection_pct=pct_of(paid_cents, billed_cents) if billed_cents else None;"
        " overdue_cents=overdue_cents; overdue_invoices=overdue_invoices;"
        " state='overdue' if overdue_cents else 'collecting'",
        "'collections_overdue' if total('overdue_cents') else 'collections_current'",
        "buyers=len(entries); billed_cents=total('billed_cents');"
        " paid_cents=total('paid_cents');"
        " outstanding_cents=total('billed_cents') - total('paid_cents');"
        " overdue_cents=total('overdue_cents')",
    )
