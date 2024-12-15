"""Shipment document completeness and buyer concentration.

A shipment is only as good as its paper: the packing list must cover
the shipped pieces, a final audit must have accepted the lot, an
invoice must exist for the order, tracking must be recorded, and any
letter-of-credit milestones must have been claimed. The documents
check names every missing piece instead of answering a bare no.

Buyer concentration answers the planning question behind the order
book: how much open value sits with the largest buyer, summarised
with a Herfindahl index over buyer shares.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int


def shipment_documents(session: Session, shipment_id: int) -> Payload:
    """Document completeness for one shipment, missing pieces named."""
    shipment = get_record(session, entity("shipment"), shipment_id)
    po_id = row_int(shipment, "po_id")
    shipment_documents_quantity = row_int(shipment, "quantity")
    shipment_documents_cartons = session.fetchone(
        "SELECT COUNT(*) AS cartons, COALESCE(SUM(c.quantity), 0) AS pieces,"
        " COALESCE(SUM(CAST(c.gross_weight_kg AS REAL)), 0) AS weight_kg"
        " FROM shipment_cartons sc JOIN cartons c ON c.id = sc.carton_id"
        " WHERE sc.shipment_id = ?",
        (shipment_id,),
    )
    linked_pieces = (
        row_int(shipment_documents_cartons, "pieces") if shipment_documents_cartons else 0
    )
    final = session.fetchone(
        "SELECT result FROM inspections WHERE po_id = ? AND kind = 'final'"
        " AND status = 'closed' ORDER BY inspected_date DESC, id DESC LIMIT 1",
        (po_id,),
    )
    final_result = str(final["result"]) if final else "none"
    shipment_documents_invoices = session.fetchone(
        "SELECT COUNT(*) AS invoices, COALESCE(SUM(amount_cents), 0) AS amount,"
        " COALESCE(SUM(paid_cents), 0) AS paid FROM invoices"
        " WHERE po_id = ? AND status != 'void'",
        (po_id,),
    )
    invoice_count = (
        row_int(shipment_documents_invoices, "invoices") if shipment_documents_invoices else 0
    )
    invoice_amount = (
        row_int(shipment_documents_invoices, "amount") if shipment_documents_invoices else 0
    )
    invoice_paid = (
        row_int(shipment_documents_invoices, "paid") if shipment_documents_invoices else 0
    )
    lc = session.fetchone(
        "SELECT COALESCE(SUM(amount_cents), 0) AS total,"
        " COALESCE(SUM(CASE WHEN status IN ('claimed', 'paid')"
        " THEN amount_cents ELSE 0 END), 0) AS claimed,"
        " COALESCE(SUM(CASE WHEN status = 'paid' THEN amount_cents ELSE 0 END), 0) AS paid"
        " FROM lc_milestones WHERE po_id = ?",
        (po_id,),
    )
    lc_total = row_int(lc, "total") if lc else 0
    lc_claimed = row_int(lc, "claimed") if lc else 0
    tracking = str(shipment["tracking_ref"] or "")
    missing: list[str] = []
    if linked_pieces < shipment_documents_quantity:
        missing.append("cartons_not_linked")
    if final_result != "accept":
        missing.append("final_inspection_not_accepted")
    if not invoice_count:
        missing.append("invoice_missing")
    if not tracking:
        missing.append("tracking_missing")
    if lc_total and lc_claimed < lc_total:
        missing.append("lc_unclaimed")
    return {
        "shipment": shipment["code"],
        "po_id": po_id,
        "quantity": shipment_documents_quantity,
        "linked_cartons": row_int(shipment_documents_cartons, "cartons")
        if shipment_documents_cartons
        else 0,
        "linked_pieces": linked_pieces,
        "linked_weight_kg": str(
            v.quantize(
                Decimal(str(shipment_documents_cartons["weight_kg"]))
                if shipment_documents_cartons
                else Decimal(0),
                "0.01",
            )
        ),
        "final_inspection": final_result,
        "invoices": invoice_count,
        "invoice_amount_cents": invoice_amount,
        "invoice_paid_cents": invoice_paid,
        "invoice_balance_cents": invoice_amount - invoice_paid,
        "lc_total_cents": lc_total,
        "lc_claimed_cents": lc_claimed,
        "lc_paid_cents": row_int(lc, "paid") if lc else 0,
        "tracking_ref": tracking,
        "missing": missing,
        "verdict": "complete" if not missing else "incomplete",
    }


def buyer_concentration(session: Session) -> Payload:
    """Open order value share by buyer with a Herfindahl index."""
    buyer_concentration_rows = session.fetchall(
        "SELECT b.code AS buyer, COUNT(*) AS orders,"
        " COALESCE(SUM(p.quantity * p.unit_price_cents), 0) AS value_cents"
        " FROM purchase_orders p JOIN buyers b ON b.id = p.buyer_id"
        " WHERE p.status IN ('confirmed', 'in_production')"
        " GROUP BY b.code ORDER BY value_cents DESC, b.code"
    )
    buyer_concentration_total = sum(row_int(row, "value_cents") for row in buyer_concentration_rows)
    out: list[Payload] = []
    herfindahl = Decimal(0)
    for row in buyer_concentration_rows:
        buyer_concentration_value = row_int(row, "value_cents")
        buyer_concentration_share = (
            Decimal(buyer_concentration_value * 100) / Decimal(buyer_concentration_total)
            if buyer_concentration_total
            else Decimal(0)
        )
        herfindahl += buyer_concentration_share * buyer_concentration_share
        out.append(
            {
                "buyer": row["buyer"],
                "orders": row_int(row, "orders"),
                "value_cents": buyer_concentration_value,
                "share_pct": str(v.quantize(buyer_concentration_share, "0.01")),
            }
        )
    top_share = Decimal(str(out[0]["share_pct"])) if out else Decimal(0)
    if not out:
        buyer_concentration_verdict = "no_open_orders"
    elif top_share > 50:
        buyer_concentration_verdict = "concentrated"
    else:
        buyer_concentration_verdict = "diversified"
    return {
        "buyers": len(out),
        "open_value_cents": buyer_concentration_total,
        "top_buyer": out[0]["buyer"] if out else "",
        "top_share_pct": str(v.quantize(top_share, "0.01")),
        "herfindahl": str(v.quantize(herfindahl, "1")),
        "rows": out,
        "verdict": buyer_concentration_verdict,
    }
