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
- concentration: share of factory open order value, up to 15.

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

from stitchledger import validate as v
from stitchledger.records import get_record
from stitchledger.render import Payload, dated_payload
from stitchledger.specs import entity
from stitchledger.store import Session, require_row, row_int

AGEING_BUCKETS = ("current", "1_30", "31_60", "61_90", "over_90")


def _share(part: int, whole: int, points: int) -> Decimal:
    """Component points for a share; an empty denominator scores zero."""
    if whole <= 0:
        return Decimal(0)
    return Decimal(points) * Decimal(part) / Decimal(whole)


def _band(score: Decimal) -> str:
    if score >= 75:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "watch"
    return "low"


def buyer_risk_board(session: Session, *, as_of: date) -> Payload:
    """Composite buyer risk scores, worst first, components stated."""
    buyer_risk_rows = session.fetchall(
        "SELECT b.code AS buyer, b.status,"
        " COALESCE((SELECT SUM(quantity * unit_price_cents) FROM purchase_orders"
        "   WHERE buyer_id = b.id AND status IN ('confirmed','in_production')), 0)"
        "   AS open_value_cents,"
        " (SELECT COUNT(*) FROM purchase_orders WHERE buyer_id = b.id"
        "   AND status IN ('confirmed','in_production')) AS open_orders,"
        " (SELECT COUNT(*) FROM purchase_orders WHERE buyer_id = b.id"
        "   AND status IN ('confirmed','in_production') AND ship_date < :as_of)"
        "   AS late_open_orders,"
        " COALESCE((SELECT SUM(amount_cents) FROM invoices"
        "   WHERE buyer_id = b.id AND status != 'void'), 0) AS invoiced_cents,"
        " COALESCE((SELECT SUM(paid_cents) FROM invoices"
        "   WHERE buyer_id = b.id AND status != 'void'), 0) AS paid_cents,"
        " COALESCE((SELECT SUM(amount_cents - paid_cents) FROM invoices"
        "   WHERE buyer_id = b.id AND status IN ('issued','part_paid','overdue')"
        "   AND due_date < :as_of), 0) AS overdue_cents,"
        " (SELECT COUNT(*) FROM audit_findings WHERE buyer_id = b.id"
        "   AND status != 'closed' AND severity = 'critical') AS critical_open,"
        " (SELECT COUNT(*) FROM audit_findings WHERE buyer_id = b.id"
        "   AND status != 'closed' AND severity = 'major') AS major_open"
        " FROM buyers b WHERE b.status != 'closed' ORDER BY b.code",
        {"as_of": as_of.isoformat()},
    )
    factory_open = sum(row_int(row, "open_value_cents") for row in buyer_risk_rows)
    scored: list[Payload] = []
    for row in buyer_risk_rows:
        invoiced = row_int(row, "invoiced_cents")
        outstanding = invoiced - row_int(row, "paid_cents")
        components = {
            "overdue_points": _share(row_int(row, "overdue_cents"), outstanding, 30),
            "unpaid_points": _share(outstanding, invoiced, 20),
            "findings_points": Decimal(
                min(20, 10 * row_int(row, "critical_open") + 4 * row_int(row, "major_open"))
            ),
            "late_points": _share(
                row_int(row, "late_open_orders"), row_int(row, "open_orders"), 15
            ),
            "concentration_points": _share(row_int(row, "open_value_cents"), factory_open, 15),
        }
        buyer_risk_score = sum(components.values(), Decimal(0))
        scored.append(
            {
                "buyer": row["buyer"],
                "status": row["status"],
                "risk_score": str(v.quantize(buyer_risk_score, "0.1")),
                "band": _band(buyer_risk_score),
                **{name: str(v.quantize(points, "0.1")) for name, points in components.items()},
                "open_value_cents": row_int(row, "open_value_cents"),
                "outstanding_cents": outstanding,
                "overdue_cents": row_int(row, "overdue_cents"),
            }
        )
    scored.sort(key=lambda item: (-Decimal(str(item["risk_score"])), str(item["buyer"])))
    bands = {
        band: sum(1 for item in scored if item["band"] == band)
        for band in ("low", "watch", "high", "critical")
    }
    if bands["critical"]:
        buyer_risk_verdict = "critical_present"
    elif bands["high"]:
        buyer_risk_verdict = "high_present"
    elif bands["watch"]:
        buyer_risk_verdict = "watch_present"
    else:
        buyer_risk_verdict = "calm"
    return dated_payload(
        as_of,
        buyers=len(scored),
        factory_open_value_cents=factory_open,
        by_band=bands,
        rows=scored,
        verdict=buyer_risk_verdict,
    )


def _bucket(days_overdue: int) -> str:
    if days_overdue <= 0:
        return "current"
    if days_overdue <= 30:
        return "1_30"
    if days_overdue <= 60:
        return "31_60"
    if days_overdue <= 90:
        return "61_90"
    return "over_90"


def buyer_payment_profile(session: Session, buyer_id: int, *, as_of: date) -> Payload:
    """Invoice ageing, weighted days overdue and penalty recovery."""
    buyer = get_record(session, entity("buyer"), buyer_id)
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
    notes = session.fetchone(
        "SELECT"
        " COALESCE((SELECT SUM(dn.amount_cents) FROM debit_notes dn"
        "   JOIN purchase_orders po ON po.id = dn.po_id"
        "   WHERE po.buyer_id = :buyer_id), 0) AS issued_cents,"
        " COALESCE((SELECT SUM(dn.paid_cents) FROM debit_notes dn"
        "   JOIN purchase_orders po ON po.id = dn.po_id"
        "   WHERE po.buyer_id = :buyer_id), 0) AS recovered_cents,"
        " COALESCE((SELECT SUM(dn.amount_cents - dn.paid_cents) FROM debit_notes dn"
        "   JOIN purchase_orders po ON po.id = dn.po_id"
        "   WHERE po.buyer_id = :buyer_id AND dn.status != 'settled'), 0) AS open_cents,"
        " COALESCE((SELECT SUM(pa.amount_cents) FROM penalty_accruals pa"
        "   JOIN purchase_orders po ON po.id = pa.po_id"
        "   WHERE po.buyer_id = :buyer_id AND pa.status IN ('accrued','invoiced')), 0)"
        "   AS penalty_open_cents,"
        " COALESCE((SELECT SUM(pa.amount_cents) FROM penalty_accruals pa"
        "   JOIN purchase_orders po ON po.id = pa.po_id"
        "   WHERE po.buyer_id = :buyer_id AND pa.status = 'waived'), 0)"
        "   AS penalty_waived_cents",
        {"buyer_id": buyer_id},
    )
    notes = require_row(notes, "aggregate")
    issued_notes = row_int(notes, "issued_cents")
    recovered = row_int(notes, "recovered_cents")
    if ageing["over_90"]:
        buyer_payment_verdict = "severe_overdue"
    elif outstanding > ageing["current"]:
        buyer_payment_verdict = "overdue_present"
    elif outstanding:
        buyer_payment_verdict = "current"
    else:
        buyer_payment_verdict = "settled"
    return {
        "buyer": buyer["code"],
        "as_of": as_of.isoformat(),
        "payment_terms_days": buyer["payment_terms_days"],
        "invoices": len(buyer_payment_invoices),
        "invoiced_cents": invoiced,
        "paid_cents": paid,
        "outstanding_cents": outstanding,
        "paid_ratio_pct": str(v.quantize(Decimal(paid * 100) / invoiced)) if invoiced else None,
        "ageing_cents": ageing,
        "weighted_days_overdue": (
            str(v.quantize(weighted_days / outstanding, "0.1")) if outstanding else "0.0"
        ),
        "oldest_overdue_invoice": oldest_overdue,
        "debit_notes_issued_cents": issued_notes,
        "debit_notes_recovered_cents": recovered,
        "debit_notes_open_cents": row_int(notes, "open_cents"),
        "debit_recovery_pct": (
            str(v.quantize(Decimal(recovered * 100) / issued_notes)) if issued_notes else None
        ),
        "penalty_open_cents": row_int(notes, "penalty_open_cents"),
        "penalty_waived_cents": row_int(notes, "penalty_waived_cents"),
        "verdict": buyer_payment_verdict,
    }


def credit_headroom(
    session: Session,
    buyer_id: int,
    *,
    as_of: date,
    credit_limit_cents: int,
    proposed_order_cents: int = 0,
) -> Payload:
    """Exposure against a stated credit limit, with a proposed order."""
    credit_headroom_limit = v.positive_int(credit_limit_cents, "credit_limit_cents")
    proposed = v.nonnegative_int(proposed_order_cents, "proposed_order_cents")
    buyer = get_record(session, entity("buyer"), buyer_id)
    row = session.fetchone(
        "SELECT"
        " COALESCE((SELECT SUM(quantity * unit_price_cents) FROM purchase_orders"
        "   WHERE buyer_id = :buyer_id AND status IN ('confirmed','in_production')), 0)"
        "   AS open_orders_cents,"
        " COALESCE((SELECT SUM(amount_cents - paid_cents) FROM invoices"
        "   WHERE buyer_id = :buyer_id AND status IN ('issued','part_paid','overdue')), 0)"
        "   AS outstanding_cents,"
        " COALESCE((SELECT SUM(dn.amount_cents - dn.paid_cents) FROM debit_notes dn"
        "   JOIN purchase_orders po ON po.id = dn.po_id"
        "   WHERE po.buyer_id = :buyer_id AND dn.status != 'settled'), 0)"
        "   AS debit_open_cents",
        {"buyer_id": buyer_id},
    )
    row = require_row(row, "aggregate")
    open_orders = row_int(row, "open_orders_cents")
    outstanding = row_int(row, "outstanding_cents")
    debit_open = row_int(row, "debit_open_cents")
    exposure = open_orders + outstanding + debit_open
    utilisation = Decimal(exposure * 100) / Decimal(credit_headroom_limit)
    headroom = credit_headroom_limit - exposure
    if exposure > credit_headroom_limit:
        credit_headroom_verdict = "over_limit"
    elif proposed > headroom:
        credit_headroom_verdict = "proposed_exceeds"
    elif utilisation >= 80:
        credit_headroom_verdict = "tight"
    else:
        credit_headroom_verdict = "comfortable"
    return {
        "buyer": buyer["code"],
        "as_of": as_of.isoformat(),
        "credit_limit_cents": credit_headroom_limit,
        "open_orders_cents": open_orders,
        "outstanding_invoices_cents": outstanding,
        "open_debit_notes_cents": debit_open,
        "exposure_cents": exposure,
        "exposure_usd": v.format_money(exposure),
        "utilisation_pct": str(v.quantize(utilisation)),
        "headroom_cents": headroom,
        "proposed_order_cents": proposed,
        "proposed_fits": proposed <= headroom,
        "verdict": credit_headroom_verdict,
    }
