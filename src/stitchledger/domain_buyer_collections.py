"""Buyer collections board: billed, collected and overdue by buyer.

Invoice ageing buckets the whole ledger; collections names which
buyer the cash is waiting on. Collection share and overdue count
per buyer decide whether credit control chases terms or a name.
Each row is one buyer's money in that buyer's currency, so board
totals state per-currency sums, never one mixed total.
"""

from __future__ import annotations

from stitchledger.boards import board_row

buyer_collections_board = board_row(
    "buyer_collections_board",
    "SELECT b.code AS buyer, b.currency, COUNT(*) AS invoices,"
    " SUM(i.amount_cents) AS billed_cents,"
    " SUM(i.paid_cents) AS paid_cents,"
    " SUM(CASE WHEN i.due_date < ? AND i.paid_cents < i.amount_cents"
    "     THEN i.amount_cents - i.paid_cents ELSE 0 END) AS overdue_cents,"
    " SUM(CASE WHEN i.due_date < ? AND i.paid_cents < i.amount_cents"
    "     THEN 1 ELSE 0 END) AS overdue_invoices"
    " FROM invoices i JOIN buyers b ON b.id = i.buyer_id"
    " WHERE i.status <> 'void'"
    " GROUP BY b.code, b.currency ORDER BY b.code",
    "buyer; currency; invoices; billed_cents; paid_cents;"
    " outstanding_cents=billed_cents - paid_cents;"
    " collection_pct=pct_of(paid_cents, billed_cents) if billed_cents else None;"
    " overdue_cents; overdue_invoices;"
    " state='overdue' if overdue_cents else 'collecting'",
    "'collections_overdue' if n_where('state', 'overdue') else 'collections_current'",
    "buyers=len(entries);"
    " billed_cents_by_currency=totals_by('currency', 'billed_cents');"
    " paid_cents_by_currency=totals_by('currency', 'paid_cents');"
    " outstanding_cents_by_currency=totals_by('currency', 'outstanding_cents');"
    " overdue_cents_by_currency=totals_by('currency', 'overdue_cents')",
    doc="""Billed, paid and overdue invoice value grouped by buyer.

    Void invoices never billed the buyer and stay out; every other
    invoice counts at face value, with the unpaid remainder of a
    past-due invoice stated as overdue rather than merely open.
    Totals group by buyer currency: cents in different currencies
    never add into one figure.
    """,
)
