"""Finance rules: invoice payment, shipment creation guards, ageing."""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.domain_quality import require_releasable
from stitchledger.errors import bad_transition, refused, unusable
from stitchledger.records import create_record, get_record, resolve_ref
from stitchledger.render import Payload, dated_payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int


def pay_invoice(session: Session, key: object, *, amount: object, actor: str) -> Payload:
    """Record a payment; overpayment and paying a void invoice refuse."""
    cents = v.money_range(amount, "amount")
    with session.transaction():
        invoice = get_record(session, entity("invoice"), key)
        if invoice["status"] in {"paid", "void"}:
            raise bad_transition(f"invoice is {invoice['status']} and cannot be paid")
        paid_before = row_int(invoice, "paid_cents")
        paid = paid_before + cents
        pay_invoice_total = row_int(invoice, "amount_cents")
        if paid > pay_invoice_total:
            raise refused(
                "overpayment",
                f"payment exceeds outstanding {v.format_money(pay_invoice_total - paid_before)}",
                outstanding_cents=pay_invoice_total - paid_before,
            )
        status = "paid" if paid == pay_invoice_total else "part_paid"
        session.update(
            "invoices",
            row_int(invoice, "id"),
            {"paid_cents": paid, "status": status},
            action="invoice.pay",
            expect={"paid_cents": paid_before},
        )
        result = get_record(session, entity("invoice"), row_int(invoice, "id"))
        result["outstanding_cents"] = pay_invoice_total - paid
        return result


def create_shipment(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Create a shipment only for an AQL-released PO with packed cartons."""
    with session.transaction():
        po_id = resolve_ref(session, "purchase_orders", raw.get("po_id"), "po_id")
        require_releasable(session, po_id)
        shipment_quantity = v.positive_int(raw.get("quantity"), "quantity")
        packed = session.scalar_int(
            "SELECT COALESCE(SUM(quantity), 0) AS n FROM cartons"
            " WHERE po_id = ? AND status IN ('packed', 'labelled')",
            (po_id,),
        )
        already = session.scalar_int(
            "SELECT COALESCE(SUM(quantity), 0) AS n FROM shipments"
            " WHERE po_id = ? AND status != 'cancelled'",
            (po_id,),
        )
        if shipment_quantity > packed - already:
            raise refused(
                "insufficient_packed",
                f"shipment of {shipment_quantity} exceeds packed and unshipped {packed - already}",
                packed=packed,
                already_shipped=already,
            )
        return create_record(session, entity("shipment"), raw, internal=True)


def invoice_ageing(session: Session, *, as_of: date) -> Payload:
    """Outstanding receivables bucketed by days past due, set-based."""
    invoice_ageing_rows = session.fetchall(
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
    by_bucket = {str(r["bucket"]): r for r in invoice_ageing_rows}
    out = [
        {
            "bucket": bucket,
            "invoices": row_int(by_bucket[bucket], "invoices") if bucket in by_bucket else 0,
            "outstanding_cents": row_int(by_bucket[bucket], "outstanding_cents")
            if bucket in by_bucket
            else 0,
        }
        for bucket in order
    ]
    return dated_payload(
        as_of, total_outstanding_cents=sum(row_int(r, "outstanding_cents") for r in out), rows=out
    )


def buyer_exposure(session: Session, buyer_id: int) -> Payload:
    """Open order value plus outstanding invoices for one buyer."""
    buyer = get_record(session, entity("buyer"), buyer_id)
    buyer_exposure_row = session.fetchone(
        "SELECT"
        " COALESCE((SELECT SUM(quantity * unit_price_cents) FROM purchase_orders"
        "   WHERE buyer_id = ? AND status IN ('confirmed','in_production')), 0) AS open_orders,"
        " COALESCE((SELECT SUM(amount_cents - paid_cents) FROM invoices"
        "   WHERE buyer_id = ? AND status IN ('issued','part_paid','overdue')), 0) AS outstanding",
        (buyer_id, buyer_id),
    )
    if buyer_exposure_row is None:  # aggregate SELECT always yields one row
        raise unusable("db_corrupt", "aggregate query returned no row")
    open_orders = row_int(buyer_exposure_row, "open_orders")
    outstanding = row_int(buyer_exposure_row, "outstanding")
    return {
        "buyer": buyer["code"],
        "open_order_value_cents": open_orders,
        "outstanding_invoice_cents": outstanding,
        "total_exposure_cents": open_orders + outstanding,
        "total_exposure_usd": v.format_money(open_orders + outstanding),
    }


def invoice_dunning_board(
    session: Session, *, as_of: date, escalation_days: int = 30, hold_days: int = 60
) -> Payload:
    """Unpaid invoices as a dunning action queue, oldest debt first.

    Ageing buckets total the receivables; this board names the next
    action per invoice. Days past due place each outstanding invoice
    at reminder, escalation, or shipment-hold stage against stated
    thresholds, so collections work is a queue with owners and
    amounts rather than a bucket total nobody acts on. Paid and void
    invoices never enter the queue, and part payments reduce the
    outstanding figure the stage is judged on.
    """
    escalation = v.require_range(
        v.parse_int(escalation_days, "escalation_days"), "escalation_days", 1, 365
    )
    hold = v.require_range(v.parse_int(hold_days, "hold_days"), "hold_days", 2, 730)
    if hold <= escalation:
        raise refused(
            "bad_thresholds", "hold_days must exceed escalation_days so stages stay ordered"
        )
    dunning_rows = session.fetchall(
        "SELECT i.code AS invoice, b.code AS buyer, po.code AS po,"
        " i.due_date, i.status, i.amount_cents, i.paid_cents,"
        " i.amount_cents - i.paid_cents AS outstanding_cents,"
        " CAST(julianday(?) - julianday(i.due_date) AS INTEGER) AS days_overdue"
        " FROM invoices i JOIN buyers b ON b.id = i.buyer_id"
        " JOIN purchase_orders po ON po.id = i.po_id"
        " WHERE i.status IN ('issued', 'part_paid', 'overdue')"
        " AND i.amount_cents > i.paid_cents"
        " ORDER BY days_overdue DESC, outstanding_cents DESC, i.code",
        (as_of.isoformat(),),
    )
    entries: list[Payload] = []
    stage_counts = {"current": 0, "reminder": 0, "escalation": 0, "hold_shipment": 0}
    stage_cents = dict.fromkeys(stage_counts, 0)
    hold_buyers: list[str] = []
    for dunning_row in dunning_rows:
        days = row_int(dunning_row, "days_overdue")
        outstanding = row_int(dunning_row, "outstanding_cents")
        if days >= hold:
            stage = "hold_shipment"
            action = "hold further shipments pending payment or security"
            if str(dunning_row["buyer"]) not in hold_buyers:
                hold_buyers.append(str(dunning_row["buyer"]))
        elif days >= escalation:
            stage = "escalation"
            action = "escalate to buyer finance contact with statement"
        elif days >= 0:
            stage = "reminder"
            action = "send payment reminder with invoice copy"
        else:
            stage = "current"
            action = "no action until due date"
        stage_counts[stage] += 1
        stage_cents[stage] += outstanding
        entries.append(
            {
                "invoice": dunning_row["invoice"],
                "buyer": dunning_row["buyer"],
                "po": dunning_row["po"],
                "due_date": dunning_row["due_date"],
                "status": dunning_row["status"],
                "amount_cents": row_int(dunning_row, "amount_cents"),
                "paid_cents": row_int(dunning_row, "paid_cents"),
                "outstanding_cents": outstanding,
                "outstanding_usd": v.format_money(outstanding),
                "days_overdue": days,
                "stage": stage,
                "next_action": action,
            }
        )
    verdict = (
        "shipment_hold_recommended"
        if stage_counts["hold_shipment"]
        else "escalation_present"
        if stage_counts["escalation"]
        else "reminders_due"
        if stage_counts["reminder"]
        else "collections_current"
    )
    return dated_payload(
        as_of,
        verdict=verdict,
        escalation_days=escalation,
        hold_days=hold,
        open_invoices=len(entries),
        total_outstanding_cents=sum(stage_cents.values()),
        overdue_outstanding_cents=sum(
            cents for stage, cents in stage_cents.items() if stage != "current"
        ),
        stage_counts=stage_counts,
        stage_outstanding_cents=stage_cents,
        hold_buyers=sorted(hold_buyers),
        rows=entries,
    )
