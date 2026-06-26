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

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, dated_payload
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_int

certificate_expiry = board_row(
    "certificate_expiry",
    "SELECT code, kind, issuer, scope, expiry_date, status FROM certificates"
    " WHERE status != 'revoked' ORDER BY expiry_date, code",
    "code; kind; issuer; scope; expiry_date; days_to_expiry=days_to(expiry_date); status;"
    " state='expired' if status == 'expired' or days_to_expiry < 0"
    " else 'expiring' if days_to_expiry <= warn_days else 'valid'",
    "'expired_present' if n_where('state', 'expired')"
    " else 'expiring_soon' if n_where('state', 'expiring') else 'all_valid'",
    "warn_days=warn_days; expired=n_where('state', 'expired');"
    " expiring=n_where('state', 'expiring')",
    board_params="warn_days:int=90:1..730",
    doc="Every live certificate with days to expiry and warning state.",
)


def buyer_compliance(session: Session, buyer_id: int, *, as_of: date) -> BoardResult:
    """Audit readiness for one buyer: findings, CAPA and certificates."""
    compliance_buyer = fetch_record(session, "buyer", buyer_id)
    findings = session.fetchall( "SELECT severity, status, COUNT(*) AS findings,"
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
    capa = session.fetch_aggregate( "SELECT COUNT(*) AS open_actions,"
        " COALESCE(SUM(CASE WHEN c.due_date < ? THEN 1 ELSE 0 END), 0) AS overdue_actions"
        + rt.CAPA_FINDING_FROM +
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
    return buyer_compliance_verdict, dated_payload( as_of, buyer=compliance_buyer["code"],
        open_orders=open_orders,
        open_findings=open_findings,
        critical_open=critical_open,
        overdue_findings=overdue_findings,
        findings_by_severity=[
            {
                "severity": row["severity"],
                "status": row["status"],
                "findings": row_int(row, "findings"),
                "overdue": row_int(row, "overdue"),
            }
            for row in findings
        ],
        capa_open_actions=row_int(capa, "open_actions"),
        capa_overdue_actions=row_int(capa, "overdue_actions"),
        certificates_expired=certificates["expired"],
        certificates_expiring=certificates["expiring"],
    )


# Money already owed, one row per item with its ISO-week Monday and
# the buyer currency its cents are denominated in (invoice buyer, or
# the LC order's buyer).
_CASH_ITEMS = (
    "SELECT i.due_date, i.amount_cents - i.paid_cents AS amount,"
    " 'invoice' AS kind, b.currency"
    " FROM invoices i JOIN buyers b ON b.id = i.buyer_id"
    " WHERE i.status IN ('issued', 'part_paid', 'overdue')"
    " AND i.amount_cents > i.paid_cents"
    " UNION ALL"
    " SELECT m.due_date, m.amount_cents, 'lc', b.currency"
    " FROM lc_milestones m JOIN purchase_orders po ON po.id = m.po_id"
    " JOIN buyers b ON b.id = po.buyer_id"
    " WHERE m.status IN ('pending', 'due', 'overdue')"
)
_WEEK_OF = ( "date(due_date, '-' || ((CAST(strftime('%w', due_date) AS INTEGER) + 6) % 7)"
    " || ' days')"
)


def _cash_forecast_derived(session: Session, *, as_of: date, weeks: int = 8) -> dict[str, object]:
    """Derive the cash-forecast window and per-currency edge totals."""
    week_count = v.require_range(v.parse_int(weeks, "weeks"), "weeks", 1, 52)
    monday = as_of - timedelta(days=as_of.weekday())
    horizon_end = monday + timedelta(weeks=week_count)
    edge_rows = session.fetchall(declared_sql("WITH items AS (", _CASH_ITEMS, ")",
        " SELECT currency,",
        "  COALESCE(SUM(CASE WHEN ", _WEEK_OF, " < ? THEN amount END), 0)",
        "    AS overdue_cents,",
        "  COALESCE(SUM(CASE WHEN ", _WEEK_OF, " >= ? THEN amount END), 0)",
        "    AS beyond_cents",
        " FROM items GROUP BY currency ORDER BY currency"),
        (monday.isoformat(), horizon_end.isoformat()),
    )
    overdue = {str(row["currency"]): row_int(row, "overdue_cents") for row in edge_rows}
    beyond = {str(row["currency"]): row_int(row, "beyond_cents") for row in edge_rows}
    return {"week_count": week_count, "monday": monday.isoformat(),
        "horizon_end": horizon_end.isoformat(),
        "overdue_cents_by_currency": overdue,
        "beyond_cents_by_currency": beyond,
        # Presence, not mixed magnitude, decides the verdict.
        "overdue_present": any(cents > 0 for cents in overdue.values()),
    }


cash_forecast = board_row(
    "cash_forecast",
    declared_sql("WITH RECURSIVE slots(week_start) AS (",
    " SELECT ? UNION ALL SELECT date(week_start, '+7 days') FROM slots",
    " WHERE week_start < date(?, '-7 days')),",
    " items AS (", _CASH_ITEMS, "),",
    " currencies AS (SELECT DISTINCT currency FROM items),",
    " grouped AS (",
    "  SELECT MAX(", _WEEK_OF, ", ?) AS week_start, currency,",
    "   SUM(CASE WHEN kind = 'invoice' THEN amount ELSE 0 END) AS invoices_cents,",
    "   SUM(CASE WHEN kind = 'lc' THEN amount ELSE 0 END) AS lc_cents,",
    "   COUNT(*) AS items",
    "  FROM items",
    "  WHERE ", _WEEK_OF, " < ?",
    "  GROUP BY 1, currency)",
    " SELECT s.week_start, c.currency,",
    "  COALESCE(g.invoices_cents, 0) AS invoices_cents,",
    "  COALESCE(g.lc_cents, 0) AS lc_cents,",
    "  COALESCE(g.items, 0) AS items,",
    "  SUM(COALESCE(g.invoices_cents, 0) + COALESCE(g.lc_cents, 0))",
    "    OVER (PARTITION BY c.currency ORDER BY s.week_start) AS cumulative_cents",
    " FROM slots s CROSS JOIN currencies c"
    " LEFT JOIN grouped g ON g.week_start = s.week_start AND g.currency = c.currency",
    " ORDER BY s.week_start, c.currency"),
    "week_start; currency; invoices_cents; lc_cents;"
    " total_cents=invoices_cents + lc_cents; cumulative_cents; items",
    "'overdue_receivables' if overdue_present else 'scheduled'",
    "weeks=week_count; overdue_cents_by_currency=overdue_cents_by_currency;"
    " beyond_horizon_cents_by_currency=beyond_cents_by_currency;"
    " forecast_total_cents_by_currency=totals_by('currency', 'total_cents');"
    " forecast_total_amount_by_currency=amounts_by("
    "   totals_by('currency', 'total_cents'));"
    " collection_share_pct_by_currency=share_pct_by("
    "   totals_by('currency', 'total_cents'), beyond_cents_by_currency)",
    params=("monday", "horizon_end", "monday", "horizon_end"),
    board_params="weeks:int=8",
    derive_fn=_cash_forecast_derived,
    doc="""Invoice balances and LC milestones due per ISO week and currency.

    Overdue amounts are pulled into the first week so they cannot
    hide behind a future date, and named separately in the counts;
    amounts beyond the horizon are named, never silently dropped.
    Rows and totals group by buyer currency, with the cumulative
    running inside each currency: cents in different currencies
    never add into one forecast figure, and a currency whose money
    all sits beyond the horizon still states its zero weeks.
    """,
)
