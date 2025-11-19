"""Shipment-invoice gap board: shipped pieces against invoiced value.

Collections names who owes; this board names what shipped but
was never invoiced, and what was invoiced beyond shipment --
revenue leakage and buyer disputes both start in that gap.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import declared_board
from stitchledger.render import BoardResult
from stitchledger.store import Session


def shipment_invoice_gap_board(session: Session, *, as_of: date) -> BoardResult:
    """Shipped pieces, invoiced value and implied gap by order.

    Void invoices never billed and stay out. Expected value is
    shipped pieces at order price; invoiced materially below
    expected is leakage, materially above is a dispute brewing.
    """
    return declared_board(
        session,
        as_of,
        "SELECT po.code AS po, po.unit_price_cents,"
        " COALESCE((SELECT SUM(s.quantity) FROM shipments s WHERE s.po_id = po.id), 0)"
        "     AS shipped_pieces,"
        " COALESCE((SELECT SUM(i.amount_cents) FROM invoices i"
        "           WHERE i.po_id = po.id AND i.status != 'void'), 0) AS invoiced_cents,"
        " COALESCE((SELECT SUM(i.paid_cents) FROM invoices i"
        "           WHERE i.po_id = po.id AND i.status != 'void'), 0) AS paid_cents"
        " FROM purchase_orders po"
        " WHERE EXISTS (SELECT 1 FROM shipments s WHERE s.po_id = po.id)"
        "    OR EXISTS (SELECT 1 FROM invoices i WHERE i.po_id = po.id AND i.status != 'void')"
        " ORDER BY po.code",
        (),
        "po=po;shipped_pieces=shipped_pieces;"
        "expected_cents=shipped_pieces * unit_price_cents;"
        "invoiced_cents=invoiced_cents;paid_cents=paid_cents;"
        "gap_cents=expected_cents - invoiced_cents;"
        "gap_pct=pct_of(gap_cents, expected_cents);"
        "state='leakage' if gap_cents * 100 > 5 * expected_cents"
        " else 'over_invoiced' if gap_cents * 100 < -5 * expected_cents"
        " else 'matched'",
        "'invoice_gap_present' if len(entries) - n_state('matched')"
        " else 'invoice_matched'",
        "orders=len(entries);gap_orders=len(entries) - n_state('matched')",
    )
