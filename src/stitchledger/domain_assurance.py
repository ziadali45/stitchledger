"""Certificate expiry, buyer compliance readiness and cash forecast.

Compliance failures are usually calendar failures: a certificate
lapsing before the buyer's audit, a critical finding still open, a
CAPA action overdue. These views put those dates in one place per
buyer. The cash forecast buckets money already owed — invoice
balances and unclaimed LC milestones — by the ISO week it falls due,
with overdue amounts pulled into the first week so they cannot hide
behind a future date.
"""

from __future__ import annotations

from datetime import date, timedelta

from stitchledger import domain_dispatch as dd
from stitchledger import validate as v
from stitchledger.boards import board
from stitchledger.errors import fail
from stitchledger.records import get_record
from stitchledger.render import BoardResult, Payload, dated_payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int


def certificate_expiry(session: Session, *, as_of: date, warn_days: int = 90) -> Payload:
    """Every live certificate with days to expiry and warning state."""
    warn = v.require_range(v.parse_int(warn_days, "warn_days"), "warn_days", 1, 730)
    certificate_expiry_rows = session.fetchall(
        "SELECT code, kind, issuer, scope, expiry_date, status FROM certificates"
        " WHERE status != 'revoked' ORDER BY expiry_date, code"
    )
    certificates: list[Payload] = []
    expired = expiring = 0
    for row in certificate_expiry_rows:
        expiry = v.parse_date(row["expiry_date"], "expiry_date")
        certificate_expiry_days = (expiry - as_of).days
        if row["status"] == "expired" or certificate_expiry_days < 0:
            certificate_expiry_state = "expired"
            expired += 1
        elif certificate_expiry_days <= warn:
            certificate_expiry_state = "expiring"
            expiring += 1
        else:
            certificate_expiry_state = "valid"
        certificates.append(
            {
                "code": row["code"],
                "kind": row["kind"],
                "issuer": row["issuer"],
                "scope": row["scope"],
                "expiry_date": expiry.isoformat(),
                "days_to_expiry": certificate_expiry_days,
                "status": row["status"],
                "state": certificate_expiry_state,
            }
        )
    certificate_expiry_verdict = (
        "expired_present" if expired else "expiring_soon" if expiring else "all_valid"
    )
    return dated_payload(
        as_of,
        warn_days=warn,
        certificates=certificates,
        expired=expired,
        expiring=expiring,
        verdict=certificate_expiry_verdict,
    )


def buyer_compliance(session: Session, buyer_id: int, *, as_of: date) -> BoardResult:
    """Audit readiness for one buyer: findings, CAPA and certificates."""
    buyer = get_record(session, entity("buyer"), buyer_id)
    findings = session.fetchall(
        "SELECT severity, status, COUNT(*) AS findings,"
        " SUM(CASE WHEN due_date < ? THEN 1 ELSE 0 END) AS overdue"
        " FROM audit_findings WHERE buyer_id = ?"
        " AND status IN ('open', 'corrective_action')"
        " GROUP BY severity, status ORDER BY severity, status",
        (as_of.isoformat(), buyer_id),
    )
    open_findings = sum(row_int(row, "findings") for row in findings)
    critical_open = sum(
        row_int(row, "findings") for row in findings if row["severity"] == "critical"
    )
    overdue_findings = sum(row_int(row, "overdue") for row in findings)
    capa = session.fetchone(
        "SELECT COUNT(*) AS open_actions,"
        " COALESCE(SUM(CASE WHEN c.due_date < ? THEN 1 ELSE 0 END), 0) AS overdue_actions"
        + dd.CAPA_FINDING_FROM +
        " WHERE f.buyer_id = ? AND c.status NOT IN ('done', 'verified')",
        (as_of.isoformat(), buyer_id),
    )
    certificates = certificate_expiry(session, as_of=as_of)
    open_orders = session.scalar_int(
        "SELECT COUNT(*) AS n FROM purchase_orders"
        " WHERE buyer_id = ? AND status IN ('confirmed', 'in_production')",
        (buyer_id,),
    )
    if critical_open or certificates["expired"]:
        buyer_compliance_verdict = "blocked"
    elif open_findings or certificates["expiring"]:
        buyer_compliance_verdict = "attention"
    else:
        buyer_compliance_verdict = "audit_ready"
    return buyer_compliance_verdict, {
        "buyer": buyer["code"],
        "as_of": as_of.isoformat(),
        "open_orders": open_orders,
        "open_findings": open_findings,
        "critical_open": critical_open,
        "overdue_findings": overdue_findings,
        "findings_by_severity": [
            {
                "severity": row["severity"],
                "status": row["status"],
                "findings": row_int(row, "findings"),
                "overdue": row_int(row, "overdue"),
            }
            for row in findings
        ],
        "capa_open_actions": row_int(capa, "open_actions") if capa else 0,
        "capa_overdue_actions": row_int(capa, "overdue_actions") if capa else 0,
        "certificates_expired": certificates["expired"],
        "certificates_expiring": certificates["expiring"],
    }


# Money already owed, one row per item with its ISO-week Monday.
_CASH_ITEMS = (
    "SELECT due_date, amount_cents - paid_cents AS amount, 'invoice' AS kind"
    " FROM invoices WHERE status IN ('issued', 'part_paid', 'overdue')"
    " AND amount_cents > paid_cents"
    " UNION ALL"
    " SELECT due_date, amount_cents, 'lc' FROM lc_milestones"
    " WHERE status IN ('pending', 'due', 'overdue')"
)
_WEEK_OF = (
    "date(due_date, '-' || ((CAST(strftime('%w', due_date) AS INTEGER) + 6) % 7)"
    " || ' days')"
)


@board(
    "WITH RECURSIVE slots(week_start) AS ("  # noqa: S608
    " SELECT ? UNION ALL SELECT date(week_start, '+7 days') FROM slots"
    " WHERE week_start < date(?, '-7 days')),"
    f" items AS ({_CASH_ITEMS}),"
    " grouped AS ("
    f"  SELECT MAX({_WEEK_OF}, ?) AS week_start,"
    "   SUM(CASE WHEN kind = 'invoice' THEN amount ELSE 0 END) AS invoices_cents,"
    "   SUM(CASE WHEN kind = 'lc' THEN amount ELSE 0 END) AS lc_cents,"
    "   COUNT(*) AS items"
    "  FROM items"
    f"  WHERE {_WEEK_OF} < ?"
    "  GROUP BY 1)"
    " SELECT s.week_start,"
    "  COALESCE(g.invoices_cents, 0) AS invoices_cents,"
    "  COALESCE(g.lc_cents, 0) AS lc_cents,"
    "  COALESCE(g.items, 0) AS items,"
    "  SUM(COALESCE(g.invoices_cents, 0) + COALESCE(g.lc_cents, 0))"
    "    OVER (ORDER BY s.week_start) AS cumulative_cents"
    " FROM slots s LEFT JOIN grouped g ON g.week_start = s.week_start"
    " ORDER BY s.week_start",
    "week_start; invoices_cents; lc_cents;"
    " total_cents=invoices_cents + lc_cents; cumulative_cents; items",
    "'overdue_receivables' if overdue_cents else 'scheduled'",
    "weeks=week_count; overdue_cents=overdue_cents;"
    " beyond_horizon_cents=beyond_cents;"
    " forecast_total_cents=total('total_cents');"
    " forecast_total_usd=v.format_money(total('total_cents'));"
    " collection_share_pct=pct_text(total('total_cents'),"
    "   total('total_cents') + beyond_cents)"
    "   if total('total_cents') + beyond_cents else '100.00'",
    params=("monday", "horizon_end", "monday", "horizon_end"),
)
def cash_forecast(
    session: Session, *, as_of: date, weeks: int = 8
) -> dict[str, object]:
    """Invoice balances and LC milestones due per ISO week.

    Overdue amounts are pulled into the first week so they cannot
    hide behind a future date, and named separately in the counts;
    amounts beyond the horizon are named, never silently dropped.
    """
    week_count = v.require_range(v.parse_int(weeks, "weeks"), "weeks", 1, 52)
    monday = as_of - timedelta(days=as_of.weekday())
    horizon_end = monday + timedelta(weeks=week_count)
    totals = session.fetchone(
        f"WITH items AS ({_CASH_ITEMS})"  # noqa: S608
        " SELECT"
        f"  COALESCE(SUM(CASE WHEN {_WEEK_OF} < ? THEN amount END), 0)"
        "    AS overdue_cents,"
        f"  COALESCE(SUM(CASE WHEN {_WEEK_OF} >= ? THEN amount END), 0)"
        "    AS beyond_cents"
        " FROM items",
        (monday.isoformat(), horizon_end.isoformat()),
    )
    if totals is None:  # aggregate without GROUP BY always answers
        fail("bad_row_value", "cash forecast totals query returned no row")
    return {
        "week_count": week_count,
        "monday": monday.isoformat(),
        "horizon_end": horizon_end.isoformat(),
        "overdue_cents": row_int(totals, "overdue_cents"),
        "beyond_cents": row_int(totals, "beyond_cents"),
    }
