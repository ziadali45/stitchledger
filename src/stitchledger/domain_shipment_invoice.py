"""Shipment-invoice gap board: shipped pieces against invoiced value.

Collections names who owes; this board names what shipped but
was never invoiced, and what was invoiced beyond shipment --
revenue leakage and buyer disputes both start in that gap.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session, row_int, row_text


def shipment_invoice_gap_board(session: Session, *, as_of: date) -> BoardResult:
    """Shipped pieces, invoiced value and implied gap by order.

    Void invoices never billed and stay out. Expected value is
    shipped pieces at order price; invoiced materially below
    expected is leakage, materially above is a dispute brewing.
    """
    gap_rows = session.fetchall(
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
    )
    gap_entries: list[Payload] = []
    leakage = 0
    for gap_row in gap_rows:
        shipped = row_int(gap_row, "shipped_pieces")
        invoiced = row_int(gap_row, "invoiced_cents")
        expected = shipped * row_int(gap_row, "unit_price_cents")
        gap_cents = expected - invoiced
        gap_share = Decimal(gap_cents) * 100 / expected if expected else Decimal(0)
        state = "leakage" if gap_share > 5 else "over_invoiced" if gap_share < -5 else "matched"
        leakage += state != "matched"
        gap_entries.append(
            {
                "po": row_text(gap_row, "po"),
                "shipped_pieces": shipped,
                "expected_cents": expected,
                "invoiced_cents": invoiced,
                "paid_cents": row_int(gap_row, "paid_cents"),
                "gap_cents": gap_cents,
                "gap_pct": v.quantize(gap_share),
                "state": state,
            }
        )
    return board_payload(
        as_of,
        gap_entries,
        "invoice_gap_present" if leakage else "invoice_matched",
        orders=len(gap_entries),
        gap_orders=leakage,
    )
