"""Schedule risk boards: TNA slippage, amendment queue, booking cutoffs.

The schedule board names open orders at risk. These boards name the
work behind the risk: which TNA owners carry overdue or blocked
tasks and how late completed tasks landed, which buyer amendments
sit stale or approved-but-unapplied with their value impact, and
which active bookings miss cutoff, sail after the ship date, or
approach cutoff short of packed quantity.
"""

from __future__ import annotations

from datetime import date

from stitchledger import report_types as rt
from stitchledger.boards import board_row
from stitchledger.domain_booking_risk import booking_cutoff_board
from stitchledger.report_types import OPEN_PO_WHERE
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session


def _tna_slippage_derived(session: Session, *, as_of: date) -> dict[str, object]:
    """Blocked and overdue tasks named, behind the per-owner rows."""
    at_risk_rows = session.fetchall(
        declared_sql(
            "SELECT po.code AS po, po.ship_date, t.name AS task,"
            " COALESCE(NULLIF(t.owner, ''), 'unassigned') AS owner,"
            " t.planned_date, t.status,"
            " MAX(CAST(julianday(?) - julianday(t.planned_date) AS INTEGER), 0) AS days_overdue"
            " FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id",
            OPEN_PO_WHERE,
            " AND (t.status = 'blocked'"
            "   OR (t.status = 'pending' AND t.planned_date < ?))"
            " ORDER BY t.planned_date, po.code, t.name",
        ),
        (as_of.isoformat(), as_of.isoformat()),
    )
    return {"at_risk": [dict(row) for row in at_risk_rows]}


tna_slippage_board = board_row(
    "tna_slippage_board",
    declared_sql(
        "SELECT COALESCE(NULLIF(t.owner, ''), 'unassigned') AS owner,"
        " COUNT(*) AS tasks,"
        " SUM(CASE WHEN t.status = 'done' THEN 1 ELSE 0 END) AS done,"
        " SUM(CASE WHEN t.status = 'pending' THEN 1 ELSE 0 END) AS pending,"
        " SUM(CASE WHEN t.status = 'blocked' THEN 1 ELSE 0 END) AS blocked,"
        " SUM(CASE WHEN t.status = 'waived' THEN 1 ELSE 0 END) AS waived,"
        " SUM(CASE WHEN t.status IN ('pending', 'blocked') AND t.planned_date < ?"
        "   THEN 1 ELSE 0 END) AS overdue,"
        " SUM(CASE WHEN t.status IN ('pending', 'blocked')"
        "   AND t.planned_date >= ? AND t.planned_date <= date(?, '+7 days')"
        "   THEN 1 ELSE 0 END) AS due_7d,"
        " SUM(CASE WHEN t.status = 'done' AND t.done_date IS NOT NULL"
        "   AND t.done_date > t.planned_date THEN 1 ELSE 0 END) AS late_done,"
        " dec_avg(CASE WHEN t.status = 'done' AND t.done_date IS NOT NULL"
        "   AND t.done_date > t.planned_date"
        "   THEN CAST(julianday(t.done_date) - julianday(t.planned_date) AS INTEGER) END)"
        "   AS avg_late_days"
        " FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id",
        OPEN_PO_WHERE,
        " GROUP BY owner ORDER BY overdue DESC, blocked DESC, owner",
    ),
    "owner; tasks; done; pending; blocked; waived; overdue; due_7d; late_done;"
    " avg_late_days=str(q(dec(avg_late_days))) if avg_late_days is not None else None;"
    " completion_pct=pct_text(done, tasks - waived);"
    " state='blocked_present' if blocked else 'overdue_present' if overdue"
    " else 'due_soon' if due_7d else 'on_track'",
    "'blocked_present' if total('blocked') else 'overdue_present' if total('overdue')"
    " else 'due_soon' if total('due_7d') else 'tna_on_track' if entries else 'no_tasks'",
    "owners=len(entries); tasks=total('tasks'); blocked=total('blocked');"
    " overdue=total('overdue'); due_7d=total('due_7d'); at_risk=at_risk",
    derive_fn=_tna_slippage_derived,
    doc="""TNA task slippage by owner, with overdue and blocked tasks named.

    Completion excludes waived tasks from the denominator. A done
    task with a done date after its planned date counts as late, and
    average slip is measured over late completions only, so one late
    task is not diluted by every punctual one.
    """,
)


amendment_queue_board = board_row(
    "amendment_queue_board",
    declared_sql(
        "SELECT a.code, a.kind, a.status, a.new_quantity, a.new_price_cents,"
        " a.new_ship_date, substr(a.created_at, 1, 10) AS created_day,"
        " po.code AS po, po.quantity, po.unit_price_cents, po.ship_date,"
        " b.code AS buyer"
        " FROM order_amendments a"
        " JOIN purchase_orders po ON po.id = a.po_id",
        rt.ORDER_BUYER_JOIN,
        " WHERE a.status IN ('proposed', 'approved') ORDER BY a.created_at, a.code",
    ),
    "code; kind; status; po; buyer; created_day;"
    " age_days=max(days_since(created_day), 0);"
    " value_delta_cents=int((new_quantity - quantity) * unit_price_cents"
    "   if kind == 'quantity'"
    "   else (new_price_cents - unit_price_cents) * quantity"
    "   if kind == 'price' else 0);"
    " ship_shift_days=between(ship_date, new_ship_date)"
    "   if kind not in ('quantity', 'price') else None;"
    " state='approved_unapplied' if status == 'approved'"
    "   else 'stale_proposed' if age_days > stale_after"
    "   else 'fresh_proposed'",
    "'stale_amendments' if n_state('stale_proposed')"
    " else 'approved_unapplied' if n_state('approved_unapplied')"
    " else 'amendments_fresh' if entries else 'no_open_amendments'",
    "stale_days=stale_after; open_amendments=len(entries);"
    " proposed=n_where('status', 'proposed');"
    " approved=n_state('approved_unapplied');"
    " stale=n_state('stale_proposed');"
    " net_value_delta_cents=int(total('value_delta_cents'));"
    " gross_value_delta_cents=int(sum(abs(entry['value_delta_cents'])"
    "   for entry in entries))",
    sort_by="(-age_days, -abs(value_delta_cents), code)",
    board_params="stale_days:int=7:0..365",
    derive="stale_after=stale_days",
    doc="""Open buyer amendments by age and value impact.

    A proposed amendment older than the stale threshold is a buyer
    decision the factory is still planning around; an approved
    amendment not yet applied is a decision already made that the
    order does not yet reflect. Value delta is measured against the
    order as it stands today.
    """,
)


__all__ = ["amendment_queue_board", "booking_cutoff_board", "tna_slippage_board"]
