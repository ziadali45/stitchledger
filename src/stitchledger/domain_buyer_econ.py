"""Buyer economics: composite risk, payment behaviour, credit headroom.

The scorecard reports facts; this module judges them. The risk board
combines five declared components into one 0-100 score per buyer so
credit attention goes to the worst exposure first, with every
component stated beside the total so the score is auditable, never a
black box:

- overdue share of outstanding invoices, up to 30 points;
- unpaid share of everything invoiced, up to 20;
- open audit findings (10 per critical, 4 per major, capped at 20);
- late share of open orders, up to 15;
- concentration: share of open order value in the buyer's own
  currency, up to 15 (cents in other currencies never enter it).

Payment profile ages outstanding invoices into buckets and weights
days overdue by cents, because one large late invoice matters more
than five small ones. Credit headroom judges exposure (open orders,
outstanding invoices and open debit notes) against a limit the
caller states as policy; the factory declares no stored limit, so
none is invented here.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.domain_analysis_common import band_at_most, q2, quotient_text, verdict_of
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, dated_payload, field_tuple, field_values
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_int

AGEING_BUCKETS = ("current", "1_30", "31_60", "61_90", "over_90")


buyer_risk_board = board_row(
    "buyer_risk_board",
    declared_sql(
        "SELECT b.code AS buyer, b.currency, b.status,",
        rt.ORDER_VALUE_SUBQUERY,
        "   WHERE buyer_id = b.id AND status IN ('confirmed','in_production')), 0)"
        "   AS open_value_cents,"
        " COALESCE((SELECT SUM(po2.quantity * po2.unit_price_cents)"
        "   FROM purchase_orders po2 JOIN buyers b2 ON b2.id = po2.buyer_id"
        "   WHERE b2.currency = b.currency AND b2.status != 'closed'"
        "   AND po2.status IN ('confirmed','in_production')), 0)"
        "   AS currency_open_value_cents,"
        " (SELECT COUNT(*) FROM purchase_orders WHERE buyer_id = b.id"
        "   AND status IN ('confirmed','in_production')) AS open_orders,"
        " (SELECT COUNT(*) FROM purchase_orders WHERE buyer_id = b.id"
        "   AND status IN ('confirmed','in_production') AND ship_date < ?)"
        "   AS late_open_orders,"
        " COALESCE((SELECT SUM(amount_cents) FROM invoices"
        "   WHERE buyer_id = b.id AND status != 'void'), 0) AS invoiced_cents,"
        " COALESCE((SELECT SUM(paid_cents) FROM invoices"
        "   WHERE buyer_id = b.id AND status != 'void'), 0) AS paid_cents,",
        rt.OUTSTANDING_SUBQUERY,
        "   WHERE buyer_id = b.id AND status IN ('issued','part_paid','overdue')"
        "   AND due_date < ?), 0) AS overdue_cents,"
        " (SELECT COUNT(*) FROM audit_findings WHERE buyer_id = b.id"
        "   AND status != 'closed' AND severity = 'critical') AS critical_open,"
        " (SELECT COUNT(*) FROM audit_findings WHERE buyer_id = b.id"
        "   AND status != 'closed' AND severity = 'major') AS major_open"
        " FROM buyers b WHERE b.status != 'closed' ORDER BY b.code",
    ),
    "buyer; currency; status;"
    " _outstanding=invoiced_cents - paid_cents;"
    " _overdue=30 * overdue_cents / _outstanding if _outstanding > 0 else dec(0);"
    " _unpaid=20 * _outstanding / invoiced_cents if invoiced_cents > 0 else dec(0);"
    " _findings=dec(min(20, 10 * critical_open + 4 * major_open));"
    " _late=15 * late_open_orders / open_orders if open_orders > 0 else dec(0);"
    " _concentration=15 * open_value_cents / currency_open_value_cents"
    "   if currency_open_value_cents > 0 else dec(0);"
    " _score=_overdue + _unpaid + _findings + _late + _concentration;"
    " risk_score=str(q(_score, '0.1'));"
    " band='critical' if _score >= 75 else 'high' if _score >= 50"
    "   else 'watch' if _score >= 25 else 'low';"
    " overdue_points=str(q(_overdue, '0.1'));"
    " unpaid_points=str(q(_unpaid, '0.1'));"
    " findings_points=str(q(_findings, '0.1'));"
    " late_points=str(q(_late, '0.1'));"
    " concentration_points=str(q(_concentration, '0.1'));"
    " open_value_cents; outstanding_cents=_outstanding; overdue_cents",
    "'critical_present' if n_where('band', 'critical')"
    " else 'high_present' if n_where('band', 'high')"
    " else 'watch_present' if n_where('band', 'watch') else 'calm'",
    "buyers=len(entries);"
    " factory_open_value_cents_by_currency=totals_by('currency', 'open_value_cents');"
    " by_band=counts_where('band', ('low', 'watch', 'high', 'critical'))",
    sort_by="(-dec(risk_score), buyer)",
    doc="Composite buyer risk scores, worst first, components stated. "
    "Concentration and the factory open total group by buyer currency.",
)


def _bucket(days_overdue: int) -> str:
    return band_at_most(
        days_overdue, ((0, "current"), (30, "1_30"), (60, "31_60"), (90, "61_90")), "over_90"
    )


def buyer_payment_profile(session: Session, buyer_id: int, *, as_of: date) -> BoardResult:
    """Invoice ageing, weighted days overdue and penalty recovery."""
    payment_buyer = fetch_record(session, "buyer", buyer_id)
    buyer_payment_invoices = session.fetchall(
        "SELECT code, amount_cents, paid_cents, due_date, status FROM invoices"
        " WHERE buyer_id = :buyer_id AND status != 'void' ORDER BY due_date, code",
        {"buyer_id": buyer_id},
    )
    ageing = dict.fromkeys(AGEING_BUCKETS, 0)
    invoiced = paid = outstanding = 0
    weighted_days = Decimal(0)
    oldest_overdue: str | None = None
    for invoice in buyer_payment_invoices:
        buyer_payment_amount = row_int(invoice, "amount_cents")
        settled = row_int(invoice, "paid_cents")
        invoiced += buyer_payment_amount
        paid += settled
        due = v.parse_date(invoice["due_date"], "due_date")
        days_overdue = (as_of - due).days
        if (
            invoice["status"] in ("issued", "part_paid", "overdue")
            and buyer_payment_amount > settled
        ):
            balance = buyer_payment_amount - settled
            outstanding += balance
            ageing[_bucket(days_overdue)] += balance
            if days_overdue > 0:
                weighted_days += Decimal(balance * days_overdue)
                if oldest_overdue is None:
                    oldest_overdue = str(invoice["code"])
    # Correlated subqueries, never a joint join: debit notes and
    # penalty accruals on the same order would cross-multiply sums.
    notes = session.fetch_aggregate(
        declared_sql(
            "SELECT COALESCE((SELECT SUM(dn.amount_cents) FROM debit_notes dn",
            rt.DEBIT_ORDER_JOIN,
            "   WHERE po.buyer_id = :buyer_id), 0) AS issued_cents,"
            " COALESCE((SELECT SUM(dn.paid_cents) FROM debit_notes dn",
            rt.DEBIT_ORDER_JOIN,
            "   WHERE po.buyer_id = :buyer_id), 0) AS recovered_cents,"
            " COALESCE((SELECT SUM(dn.amount_cents - dn.paid_cents) FROM debit_notes dn",
            rt.DEBIT_ORDER_JOIN,
            "   WHERE po.buyer_id = :buyer_id AND dn.status != 'settled'), 0) AS open_cents,",
            rt.PENALTY_SUBQUERY,
            "   JOIN purchase_orders po ON po.id = pa.po_id"
            "   WHERE po.buyer_id = :buyer_id AND pa.status IN ('accrued','invoiced')), 0)"
            "   AS penalty_open_cents,",
            rt.PENALTY_SUBQUERY,
            "   JOIN purchase_orders po ON po.id = pa.po_id"
            "   WHERE po.buyer_id = :buyer_id AND pa.status = 'waived'), 0)"
            "   AS penalty_waived_cents",
        ),
        {"buyer_id": buyer_id},
    )
    issued_notes, recovered = field_tuple(notes, row_int, "issued_cents", "recovered_cents")
    buyer_payment_verdict = verdict_of(
        (bool(ageing["over_90"]), "severe_overdue"),
        (outstanding > ageing["current"], "overdue_present"),
        (bool(outstanding), "current"),
        default="settled",
    )
    return buyer_payment_verdict, dated_payload(
        as_of,
        buyer=payment_buyer["code"],
        currency=payment_buyer["currency"],
        payment_terms_days=payment_buyer["payment_terms_days"],
        invoices=len(buyer_payment_invoices),
        invoiced_cents=invoiced,
        paid_cents=paid,
        outstanding_cents=outstanding,
        paid_ratio_pct=quotient_text(paid * 100, invoiced),
        ageing_cents=ageing,
        weighted_days_overdue=quotient_text(weighted_days, outstanding, "0.1") or "0.0",
        oldest_overdue_invoice=oldest_overdue,
        debit_notes_issued_cents=issued_notes,
        debit_notes_recovered_cents=recovered,
        **field_values(notes, row_int, debit_notes_open_cents="open_cents"),
        debit_recovery_pct=quotient_text(recovered * 100, issued_notes),
        **field_values(notes, row_int, "penalty_open_cents", "penalty_waived_cents"),
    )


def credit_headroom(
    session: Session,
    buyer_id: int,
    *,
    as_of: date,
    credit_limit_cents: int,
    proposed_order_cents: int = 0,
) -> BoardResult:
    """Exposure against a stated credit limit, with a proposed order.

    Limit, proposed order and exposure are all cents in the buyer's
    currency, named in the payload; the amount companion is that
    currency, never a presumed dollar figure.
    """
    credit_headroom_limit = v.positive_int(credit_limit_cents, "credit_limit_cents")
    proposed = v.nonnegative_int(proposed_order_cents, "proposed_order_cents")
    headroom_buyer = fetch_record(session, "buyer", buyer_id)
    row = session.fetch_aggregate(
        declared_sql(
            "SELECT",
            rt.ORDER_VALUE_SUBQUERY,
            "   WHERE buyer_id = :buyer_id AND status IN ('confirmed','in_production')), 0)"
            "   AS open_orders_cents,",
            rt.OUTSTANDING_SUBQUERY,
            "   WHERE buyer_id = :buyer_id AND status IN ('issued','part_paid','overdue')), 0)"
            "   AS outstanding_cents,"
            " COALESCE((SELECT SUM(dn.amount_cents - dn.paid_cents) FROM debit_notes dn",
            rt.DEBIT_ORDER_JOIN,
            "   WHERE po.buyer_id = :buyer_id AND dn.status != 'settled'), 0)"
            "   AS debit_open_cents",
        ),
        {"buyer_id": buyer_id},
    )
    open_orders, outstanding, debit_open = field_tuple(
        row, row_int, "open_orders_cents", "outstanding_cents", "debit_open_cents"
    )
    exposure = open_orders + outstanding + debit_open
    utilisation = Decimal(exposure * 100) / Decimal(credit_headroom_limit)
    headroom = credit_headroom_limit - exposure
    credit_headroom_verdict = verdict_of(
        (exposure > credit_headroom_limit, "over_limit"),
        (proposed > headroom, "proposed_exceeds"),
        (utilisation >= 80, "tight"),
        default="comfortable",
    )
    return credit_headroom_verdict, dated_payload(
        as_of,
        buyer=headroom_buyer["code"],
        currency=headroom_buyer["currency"],
        credit_limit_cents=credit_headroom_limit,
        open_orders_cents=open_orders,
        outstanding_invoices_cents=outstanding,
        open_debit_notes_cents=debit_open,
        exposure_cents=exposure,
        exposure_amount=v.format_money(exposure),
        utilisation_pct=q2(utilisation),
        headroom_cents=headroom,
        proposed_order_cents=proposed,
        proposed_fits=proposed <= headroom,
    )
