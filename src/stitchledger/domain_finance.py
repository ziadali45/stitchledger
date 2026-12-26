"""Finance rules: invoice payment, shipment creation guards, ageing."""

from __future__ import annotations

from datetime import date
from typing import cast

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.domain_quality import require_releasable
from stitchledger.errors import bad_transition, refuse
from stitchledger.records import create_record, fetch_record, resolve_ref
from stitchledger.render import Payload, dated_payload
from stitchledger.specs import entity
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_int


def pay_invoice(session: Session, key: object, *, amount: object, actor: str) -> Payload:
    """Record a payment; overpayment and paying a void invoice refuse."""
    cents = v.money_range(amount, "amount")
    with session.transaction():
        invoice = fetch_record(session, "invoice", key)
        if invoice["status"] in {"paid", "void"}:
            raise bad_transition(f"invoice is {invoice['status']} and cannot be paid")
        paid_before = row_int(invoice, "paid_cents")
        paid = paid_before + cents
        pay_invoice_total = row_int(invoice, "amount_cents")
        if paid > pay_invoice_total:
            refuse(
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
        result = fetch_record(session, "invoice", row_int(invoice, "id"))
        result["outstanding_cents"] = pay_invoice_total - paid
        return result


def create_shipment(session: Session, raw: dict[str, object], *, actor: str) -> Payload:
    """Create a shipment only for an AQL-released PO with packed cartons."""
    with session.transaction():
        po_id = resolve_ref(session, "purchase_orders", raw.get("po_id"), "po_id")
        require_releasable(session, po_id)
        shipment_quantity = v.positive_int(raw.get("quantity"), "quantity")
        packed = session.scalar_int(
            rt.CARTON_QTY_SELECT + " WHERE po_id = ? AND status IN ('packed', 'labelled')", (po_id,)
        )
        already = session.scalar_int(
            declared_sql(
                "SELECT COALESCE(SUM(quantity), 0) AS n FROM shipments", rt.OPEN_PO_LINES_WHERE
            ),
            (po_id,),
        )
        if shipment_quantity > packed - already:
            refuse(
                "insufficient_packed",
                f"shipment of {shipment_quantity} exceeds packed and unshipped {packed - already}",
                packed=packed,
                already_shipped=already,
            )
        return create_record(session, entity("shipment"), raw, internal=True)


def invoice_ageing(session: Session, *, as_of: date) -> Payload:
    """Outstanding receivables bucketed by days past due, set-based.

    Invoice counts bucket together, but cents state per buyer
    currency inside each bucket and in the total: receivables in
    different currencies never add into one figure.
    """
    invoice_ageing_rows = session.fetchall(
        "SELECT CASE"
        " WHEN julianday(?) - julianday(i.due_date) <= 0 THEN 'current'"
        " WHEN julianday(?) - julianday(i.due_date) <= 30 THEN '1_30'"
        " WHEN julianday(?) - julianday(i.due_date) <= 60 THEN '31_60'"
        " WHEN julianday(?) - julianday(i.due_date) <= 90 THEN '61_90'"
        " ELSE 'over_90' END AS bucket, b.currency,"
        " COUNT(*) AS invoices,"
        " SUM(i.amount_cents - i.paid_cents) AS outstanding_cents"
        " FROM invoices i JOIN buyers b ON b.id = i.buyer_id"
        " WHERE i.status IN ('issued', 'part_paid', 'overdue')"
        " GROUP BY bucket, b.currency ORDER BY b.currency",
        (as_of.isoformat(),) * 4,
    )
    order = ("current", "1_30", "31_60", "61_90", "over_90")
    buckets: dict[str, dict[str, object]] = {
        bucket: {"bucket": bucket, "invoices": 0, "outstanding_cents_by_currency": {}}
        for bucket in order
    }
    totals: dict[str, int] = {}
    for row in invoice_ageing_rows:
        entry = buckets[str(row["bucket"])]
        currency = str(row["currency"])
        cents = row_int(row, "outstanding_cents")
        entry["invoices"] = cast(int, entry["invoices"]) + row_int(row, "invoices")
        by_currency = cast("dict[str, int]", entry["outstanding_cents_by_currency"])
        by_currency[currency] = by_currency.get(currency, 0) + cents
        totals[currency] = totals.get(currency, 0) + cents
    return dated_payload(
        as_of,
        total_outstanding_cents_by_currency=dict(sorted(totals.items())),
        rows=[buckets[bucket] for bucket in order],
    )


def buyer_exposure(session: Session, buyer_id: int) -> Payload:
    """Open order value plus outstanding invoices for one buyer.

    One buyer, one currency: the payload names it and the amount
    companion is in that currency, never a presumed dollar figure.
    """
    exposure_buyer = fetch_record(session, "buyer", buyer_id)
    buyer_exposure_row = session.fetch_aggregate(
        "SELECT"
        + rt.ORDER_VALUE_SUBQUERY
        + "   WHERE buyer_id = ? AND status IN ('confirmed','in_production')), 0) AS open_orders,"
        + rt.OUTSTANDING_SUBQUERY
        + "   WHERE buyer_id = ? AND status IN ('issued','part_paid','overdue')),"
        + " 0) AS outstanding",
        (buyer_id, buyer_id),
    )
    open_orders = row_int(buyer_exposure_row, "open_orders")
    outstanding = row_int(buyer_exposure_row, "outstanding")
    return {
        "buyer": exposure_buyer["code"],
        "currency": exposure_buyer["currency"],
        "open_order_value_cents": open_orders,
        "outstanding_invoice_cents": outstanding,
        "total_exposure_cents": open_orders + outstanding,
        "total_exposure_amount": v.format_money(open_orders + outstanding),
    }


def _dunning_thresholds(
    session: Session, *, as_of: date, escalation_days: int, hold_days: int
) -> dict[str, object]:
    """Refuse unordered dunning thresholds before the board runs."""
    if hold_days <= escalation_days:
        refuse("bad_thresholds", "hold_days must exceed escalation_days so stages stay ordered")
    return {}


invoice_dunning_board = board_row(
    "invoice_dunning_board",
    "SELECT i.code AS invoice, b.code AS buyer, b.currency, po.code AS po,"
    " i.due_date, i.status, i.amount_cents, i.paid_cents,"
    " i.amount_cents - i.paid_cents AS outstanding_cents,"
    " CAST(julianday(?) - julianday(i.due_date) AS INTEGER) AS days_overdue"
    " FROM invoices i JOIN buyers b ON b.id = i.buyer_id"
    " JOIN purchase_orders po ON po.id = i.po_id"
    " WHERE i.status IN ('issued', 'part_paid', 'overdue')"
    " AND i.amount_cents > i.paid_cents"
    " ORDER BY days_overdue DESC, b.currency, outstanding_cents DESC, i.code",
    "invoice; buyer; currency; po; due_date; status; amount_cents; paid_cents;"
    " outstanding_cents; outstanding_amount=v.format_money(outstanding_cents); days_overdue;"
    " stage='hold_shipment' if days_overdue >= hold_days"
    " else 'escalation' if days_overdue >= escalation_days"
    " else 'reminder' if days_overdue >= 0 else 'current';"
    " next_action='hold further shipments pending payment or security'"
    " if stage == 'hold_shipment' else 'escalate to buyer finance contact with statement'"
    " if stage == 'escalation' else 'send payment reminder with invoice copy'"
    " if stage == 'reminder' else 'no action until due date'",
    "'shipment_hold_recommended' if n_where('stage', 'hold_shipment')"
    " else 'escalation_present' if n_where('stage', 'escalation')"
    " else 'reminders_due' if n_where('stage', 'reminder') else 'collections_current'",
    "escalation_days=escalation_days; hold_days=hold_days; open_invoices=len(entries);"
    " total_outstanding_cents_by_currency=totals_by('currency', 'outstanding_cents');"
    " overdue_outstanding_cents_by_currency=totals_by_where('currency',"
    "   'outstanding_cents', 'stage', ('reminder', 'escalation', 'hold_shipment'));"
    " stage_counts={'current': n_where('stage', 'current'),"
    " 'reminder': n_where('stage', 'reminder'),"
    " 'escalation': n_where('stage', 'escalation'),"
    " 'hold_shipment': n_where('stage', 'hold_shipment')};"
    " stage_outstanding_cents_by_currency={"
    "'current': totals_by_where('currency', 'outstanding_cents', 'stage', ('current',)),"
    " 'reminder': totals_by_where('currency', 'outstanding_cents', 'stage', ('reminder',)),"
    " 'escalation': totals_by_where('currency', 'outstanding_cents', 'stage',"
    "   ('escalation',)),"
    " 'hold_shipment': totals_by_where('currency', 'outstanding_cents', 'stage',"
    "   ('hold_shipment',))};"
    " hold_buyers=sorted_unique(names_where('stage', 'hold_shipment', 'buyer'))",
    board_params="escalation_days:int=30:1..365; hold_days:int=60:2..730",
    derive_fn=_dunning_thresholds,
    doc="""Unpaid invoices as a dunning action queue, oldest debt first.

    Ageing buckets total the receivables; this board names the next
    action per invoice. Days past due place each outstanding invoice
    at reminder, escalation, or shipment-hold stage against stated
    thresholds, so collections work is a queue with owners and
    amounts rather than a bucket total nobody acts on. Paid and void
    invoices never enter the queue, and part payments reduce the
    outstanding figure the stage is judged on. Each row names its
    buyer currency and totals group by it; the stage verdict is
    presence-based, never a mixed-currency magnitude.
    """,
)
