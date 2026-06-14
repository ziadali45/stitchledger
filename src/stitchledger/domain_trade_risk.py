"""Trade risk boards: LC exposure and certificate expiry.

Per-order LC schedules and shipment documents already answer the
single-order question. These boards answer the portfolio question:
how much letter-of-credit value is overdue or not yet scheduled
against orders about to ship, which compliance certificates lapse
inside the planning horizon, and which freight quotes are stale
paper still marked active. Dates derive state as of the stated day;
a stored status never overrides an expiry date that has passed.
"""

from __future__ import annotations

from datetime import date, timedelta

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_int


def horizon_date(as_of: date, horizon_days: int) -> date:
    days = v.require_range(v.parse_int(horizon_days, "horizon_days"), "horizon_days", 0, 365)
    return as_of + timedelta(days=days)


def lc_exposure_board(session: Session, *, as_of: date, horizon_days: int = 30) -> BoardResult:
    """LC scheduled, overdue and unscheduled value per open order.

    An order shipping inside the horizon whose milestone shares do
    not yet total 100% is under-scheduled: the unscheduled balance
    has no claim date. Overdue derives from the milestone due date,
    whatever status was last stored.
    """
    horizon = horizon_date(as_of, horizon_days)
    day = as_of.isoformat()
    lc_exposure_rows = session.fetchall(
        declared_sql("SELECT po.code AS po, b.code AS buyer, po.ship_date, po.status AS po_status,"
        " po.quantity * po.unit_price_cents AS po_value_cents,"
        " COALESCE(m.milestones, 0) AS milestones,"
        " COALESCE(m.allocated_bp, 0) AS allocated_bp,"
        " COALESCE(m.scheduled_cents, 0) AS scheduled_cents,"
        " COALESCE(m.claimed_cents, 0) AS claimed_cents,"
        " COALESCE(m.paid_cents, 0) AS paid_cents,"
        " COALESCE(m.overdue_cents, 0) AS overdue_cents,"
        " COALESCE(m.due_soon_cents, 0) AS due_soon_cents, m.next_due" , rt.ORDER_BUYER_FROM_SQL ,
        " LEFT JOIN ("
        "   SELECT po_id, COUNT(*) AS milestones, SUM(pct_bp) AS allocated_bp,"
        "   SUM(amount_cents) AS scheduled_cents,"
        "   SUM(CASE WHEN status = 'claimed' THEN amount_cents ELSE 0 END)"
        "     AS claimed_cents,"
        "   SUM(CASE WHEN status = 'paid' THEN amount_cents ELSE 0 END) AS paid_cents,"
        "   SUM(CASE WHEN status IN ('pending', 'due', 'overdue') AND due_date < ?"
        "     THEN amount_cents ELSE 0 END) AS overdue_cents,"
        "   SUM(CASE WHEN status IN ('pending', 'due') AND due_date >= ?"
        "     AND due_date <= ? THEN amount_cents ELSE 0 END) AS due_soon_cents,"
        "   MIN(CASE WHEN status IN ('pending', 'due', 'overdue')"
        "     THEN due_date END) AS next_due"
        "   FROM lc_milestones GROUP BY po_id"
        " ) m ON m.po_id = po.id"
        " WHERE po.status != 'cancelled'"
        " AND (po.status IN ('confirmed', 'in_production') OR m.po_id IS NOT NULL)"
        , rt.ORDER_BY_SHIP_DATE),
        (day, day, horizon.isoformat()),
    )
    lc_exposure_entries: list[Payload] = []
    for row in lc_exposure_rows:
        lc_exposure_value = row_int(row, "po_value_cents")
        scheduled = row_int(row, "scheduled_cents")
        allocated = row_int(row, "allocated_bp")
        ship_date = v.parse_date(row["ship_date"], "ship_date")
        if row_int(row, "overdue_cents"):
            lc_exposure_state = "overdue"
        elif allocated < 10000 and ship_date <= horizon:
            lc_exposure_state = "under_scheduled"
        elif row_int(row, "due_soon_cents"):
            lc_exposure_state = "due_soon"
        elif allocated < 10000:
            lc_exposure_state = "partial_future"
        else:
            lc_exposure_state = "covered"
        lc_exposure_entries.append(
            {
                "po": row["po"],
                "buyer": row["buyer"],
                "ship_date": row["ship_date"],
                "po_status": row["po_status"],
                "po_value_cents": lc_exposure_value,
                "milestones": row_int(row, "milestones"),
                "allocated_bp": allocated,
                "scheduled_cents": scheduled,
                "unscheduled_cents": lc_exposure_value - scheduled,
                "coverage_pct": v.percent_text(scheduled, lc_exposure_value),
                "claimed_cents": row_int(row, "claimed_cents"),
                "paid_cents": row_int(row, "paid_cents"),
                "overdue_cents": row_int(row, "overdue_cents"),
                "due_soon_cents": row_int(row, "due_soon_cents"),
                "next_due": row["next_due"],
                "state": lc_exposure_state,
            }
        )
    states = {str(row["state"]) for row in lc_exposure_entries}
    if "overdue" in states:
        lc_exposure_verdict = "lc_overdue"
    elif "under_scheduled" in states:
        lc_exposure_verdict = "under_scheduled_present"
    elif "due_soon" in states:
        lc_exposure_verdict = "due_soon_present"
    elif "partial_future" in states:
        lc_exposure_verdict = "partial_scheduled"
    elif lc_exposure_entries:
        lc_exposure_verdict = "lc_covered"
    else:
        lc_exposure_verdict = "no_open_orders"
    return lc_exposure_verdict, {
        "as_of": day,
        "horizon_days": horizon_days,
        "orders": len(lc_exposure_entries),
        "total_po_value_cents": sum(int(str(row["po_value_cents"])) for row in lc_exposure_entries),
        "total_scheduled_cents": sum(
            int(str(row["scheduled_cents"])) for row in lc_exposure_entries
        ),
        "total_unscheduled_cents": sum(
            int(str(row["unscheduled_cents"])) for row in lc_exposure_entries
        ),
        "total_overdue_cents": sum(int(str(row["overdue_cents"])) for row in lc_exposure_entries),
        "total_due_soon_cents": sum(int(str(row["due_soon_cents"])) for row in lc_exposure_entries),
        "total_paid_cents": sum(int(str(row["paid_cents"])) for row in lc_exposure_entries),
        "rows": lc_exposure_entries,
    }


def certificate_risk_board(session: Session, *, as_of: date, horizon_days: int = 90) -> BoardResult:
    """Certificates expired or expiring inside the horizon, by kind.

    Expiry derives from the expiry date: a certificate still marked
    valid whose date has passed counts as expired here, because a
    buyer audit reads the date, not the stored status. Revoked
    certificates are counted separately and never listed at risk.
    """
    horizon = horizon_date(as_of, horizon_days)
    day = as_of.isoformat()
    certificate_risk_rows = session.fetchall(
        "SELECT kind, COUNT(*) AS certificates, COUNT(DISTINCT issuer) AS issuers,"
        " SUM(CASE WHEN status != 'revoked' AND expiry_date < ? THEN 1 ELSE 0 END)"
        "   AS expired,"
        " SUM(CASE WHEN status != 'revoked' AND expiry_date >= ? AND expiry_date <= ?"
        "   THEN 1 ELSE 0 END) AS expiring_soon,"
        " SUM(CASE WHEN status != 'revoked' AND expiry_date > ? THEN 1 ELSE 0 END)"
        "   AS current,"
        " SUM(CASE WHEN status = 'revoked' THEN 1 ELSE 0 END) AS revoked,"
        " MIN(CASE WHEN status != 'revoked' THEN expiry_date END) AS earliest_expiry"
        " FROM certificates GROUP BY kind ORDER BY kind",
        (day, day, horizon.isoformat(), horizon.isoformat()),
    )
    certificate_risk_entries: list[Payload] = []
    for row in certificate_risk_rows:
        if row_int(row, "expired"):
            certificate_risk_state = "expired_present"
        elif row_int(row, "expiring_soon"):
            certificate_risk_state = "expiring_soon"
        elif row_int(row, "current"):
            certificate_risk_state = "current"
        else:
            certificate_risk_state = "revoked_only"
        certificate_risk_entries.append(
            {
                "kind": row["kind"],
                "certificates": row_int(row, "certificates"),
                "issuers": row_int(row, "issuers"),
                "expired": row_int(row, "expired"),
                "expiring_soon": row_int(row, "expiring_soon"),
                "current": row_int(row, "current"),
                "revoked": row_int(row, "revoked"),
                "earliest_expiry": row["earliest_expiry"],
                "state": certificate_risk_state,
            }
        )
    at_risk_rows = session.fetchall(
        "SELECT code, kind, issuer, expiry_date, status FROM certificates"
        " WHERE status != 'revoked' AND expiry_date <= ?"
        " ORDER BY expiry_date, code",
        (horizon.isoformat(),),
    )
    at_risk: list[Payload] = []
    for row in at_risk_rows:
        expiry = v.parse_date(row["expiry_date"], "expiry_date")
        at_risk.append(
            {
                "code": row["code"],
                "kind": row["kind"],
                "issuer": row["issuer"],
                "expiry_date": row["expiry_date"],
                "stored_status": row["status"],
                "days_to_expiry": (expiry - as_of).days,
                "state": "expired" if expiry < as_of else "expiring_soon",
            }
        )
    if any(row["state"] == "expired" for row in at_risk):
        certificate_risk_verdict = "expired_present"
    elif at_risk:
        certificate_risk_verdict = "expiring_soon"
    elif certificate_risk_entries:
        certificate_risk_verdict = "certificates_current"
    else:
        certificate_risk_verdict = "no_certificates"
    return certificate_risk_verdict, {
        "as_of": day,
        "horizon_days": horizon_days,
        "kinds": len(certificate_risk_entries),
        "expired": sum(int(str(row["expired"])) for row in certificate_risk_entries),
        "expiring_soon": sum(int(str(row["expiring_soon"])) for row in certificate_risk_entries),
        "current": sum(int(str(row["current"])) for row in certificate_risk_entries),
        "revoked": sum(int(str(row["revoked"])) for row in certificate_risk_entries),
        "rows": certificate_risk_entries,
        "at_risk": at_risk,
    }
