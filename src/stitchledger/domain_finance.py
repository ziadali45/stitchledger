"""Finance rules: invoice payment, shipment creation guards, ageing."""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.domain_quality import require_releasable
from stitchledger.errors import refused
from stitchledger.records import create_record, get_record, resolve_ref
from stitchledger.specs import entity
from stitchledger.store import Session


def pay_invoice(
    session: Session, key: object, *, amount: object, actor: str
) -> dict[str, object]:
    """Record a payment; overpayment and paying a void invoice refuse."""
    cents = v.money_range(amount, "amount")
    with session.transaction():
        invoice = get_record(session, entity("invoice"), key)
        if invoice["status"] in {"paid", "void"}:
            raise refused("bad_transition", f"invoice is {invoice['status']} and cannot be paid")
        paid = int(invoice["paid_cents"]) + cents  # type: ignore[arg-type]
        total = int(invoice["amount_cents"])  # type: ignore[arg-type]
        if paid > total:
            raise refused(
                "overpayment",
                f"payment exceeds outstanding {v.format_money(total - int(invoice['paid_cents']))}",  # type: ignore[arg-type]
                outstanding_cents=total - int(invoice["paid_cents"]),  # type: ignore[arg-type]
            )
        status = "paid" if paid == total else "part_paid"
        session.update(
            "invoices",
            int(invoice["id"]),  # type: ignore[arg-type]
            {"paid_cents": paid, "status": status},
            actor=actor,
            action="invoice.pay",
            expect={"paid_cents": int(invoice["paid_cents"])},  # type: ignore[arg-type]
        )
        result = get_record(session, entity("invoice"), int(invoice["id"]))  # type: ignore[arg-type]
        result["outstanding_cents"] = total - paid
        return result


def create_shipment(
    session: Session, raw: dict[str, object], *, actor: str
) -> dict[str, object]:
    """Create a shipment only for an AQL-released PO with packed cartons."""
    with session.transaction():
        po_id = resolve_ref(session, "purchase_orders", raw.get("po_id"), "po_id")
        require_releasable(session, po_id)
        quantity = v.positive_int(raw.get("quantity"), "quantity")
        row = session.fetchone(
            "SELECT COALESCE(SUM(quantity), 0) AS packed FROM cartons"
            " WHERE po_id = ? AND status IN ('packed', 'labelled')",
            (po_id,),
        )
        packed = int(row["packed"]) if row else 0
        shipped_row = session.fetchone(
            "SELECT COALESCE(SUM(quantity), 0) AS shipped FROM shipments"
            " WHERE po_id = ? AND status != 'cancelled'",
            (po_id,),
        )
        already = int(shipped_row["shipped"]) if shipped_row else 0
        if quantity > packed - already:
            raise refused(
                "insufficient_packed",
                f"shipment of {quantity} exceeds packed and unshipped {packed - already}",
                packed=packed,
                already_shipped=already,
            )
        return create_record(session, entity("shipment"), raw, actor=actor)


def invoice_ageing(session: Session, *, as_of: date) -> dict[str, object]:
    """Outstanding receivables bucketed by days past due, set-based."""
    rows = session.fetchall(
        "SELECT CASE"
        " WHEN julianday(?) - julianday(due_date) <= 0 THEN 'current'"
        " WHEN julianday(?) - julianday(due_date) <= 30 THEN '1_30'"
        " WHEN julianday(?) - julianday(due_date) <= 60 THEN '31_60'"
        " WHEN julianday(?) - julianday(due_date) <= 90 THEN '61_90'"
        " ELSE 'over_90' END AS bucket,"
        " COUNT(*) AS invoices,"
        " SUM(amount_cents - paid_cents) AS outstanding_cents"
        " FROM invoices WHERE status IN ('issued', 'part_paid', 'overdue')"
        " GROUP BY bucket",
        (as_of.isoformat(),) * 4,
    )
    order = ("current", "1_30", "31_60", "61_90", "over_90")
    by_bucket = {str(r["bucket"]): r for r in rows}
    out = [
        {
            "bucket": bucket,
            "invoices": int(by_bucket[bucket]["invoices"]) if bucket in by_bucket else 0,
            "outstanding_cents": int(by_bucket[bucket]["outstanding_cents"] or 0)  # type: ignore[arg-type]
            if bucket in by_bucket
            else 0,
        }
        for bucket in order
    ]
    return {
        "as_of": as_of.isoformat(),
        "total_outstanding_cents": sum(int(r["outstanding_cents"]) for r in out),
        "rows": out,
    }


def buyer_exposure(session: Session, buyer_id: int) -> dict[str, object]:
    """Open order value plus outstanding invoices for one buyer."""
    buyer = get_record(session, entity("buyer"), buyer_id)
    row = session.fetchone(
        "SELECT"
        " COALESCE((SELECT SUM(quantity * unit_price_cents) FROM purchase_orders"
        "   WHERE buyer_id = ? AND status IN ('confirmed','in_production')), 0) AS open_orders,"
        " COALESCE((SELECT SUM(amount_cents - paid_cents) FROM invoices"
        "   WHERE buyer_id = ? AND status IN ('issued','part_paid','overdue')), 0) AS outstanding",
        (buyer_id, buyer_id),
    )
    assert row is not None
    open_orders = int(row["open_orders"])  # type: ignore[arg-type]
    outstanding = int(row["outstanding"])  # type: ignore[arg-type]
    return {
        "buyer": buyer["code"],
        "open_order_value_cents": open_orders,
        "outstanding_invoice_cents": outstanding,
        "total_exposure_cents": open_orders + outstanding,
        "total_exposure_usd": v.format_money(open_orders + outstanding),
    }
