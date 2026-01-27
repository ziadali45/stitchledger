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
from decimal import Decimal

from stitchledger import domain_dispatch as dd
from stitchledger import validate as v
from stitchledger.boards import board
from stitchledger.domain_booking_risk import booking_cutoff_board
from stitchledger.domain_dispatch import OPEN_PO_WHERE
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int


def tna_slippage_board(session: Session, *, as_of: date) -> BoardResult:
    """TNA task slippage by owner, with overdue and blocked tasks named.

    Completion excludes waived tasks from the denominator. A done
    task with a done date after its planned date counts as late, and
    average slip is measured over late completions only, so one late
    task is not diluted by every punctual one.
    """
    day = as_of.isoformat()
    tna_slippage_rows = session.fetchall(
        "SELECT COALESCE(NULLIF(t.owner, ''), 'unassigned') AS owner,"  # noqa: S608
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
        "   THEN CAST(julianday(t.done_date) - julianday(t.planned_date)"
        "     AS INTEGER) END)"
        "   AS avg_late_days"
        " FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id" + OPEN_PO_WHERE +
        " GROUP BY owner ORDER BY overdue DESC, blocked DESC, owner",
        (day, day, day),
    )
    tna_slippage_entries: list[Payload] = []
    for row in tna_slippage_rows:
        tasks = row_int(row, "tasks")
        done = row_int(row, "done")
        waived = row_int(row, "waived")
        if row_int(row, "blocked"):
            tna_slippage_state = "blocked_present"
        elif row_int(row, "overdue"):
            tna_slippage_state = "overdue_present"
        elif row_int(row, "due_7d"):
            tna_slippage_state = "due_soon"
        else:
            tna_slippage_state = "on_track"
        tna_slippage_entries.append(
            {
                "owner": row["owner"],
                "tasks": tasks,
                "done": done,
                "pending": row_int(row, "pending"),
                "blocked": row_int(row, "blocked"),
                "waived": waived,
                "overdue": row_int(row, "overdue"),
                "due_7d": row_int(row, "due_7d"),
                "late_done": row_int(row, "late_done"),
                "avg_late_days": (
                    str(v.quantize(Decimal(str(row["avg_late_days"]))))
                    if row["avg_late_days"] is not None
                    else None
                ),
                "completion_pct": v.percent_text(done, tasks - waived),
                "state": tna_slippage_state,
            }
        )
    at_risk_rows = session.fetchall(
        "SELECT po.code AS po, po.ship_date, t.name AS task,"  # noqa: S608
        " COALESCE(NULLIF(t.owner, ''), 'unassigned') AS owner,"
        " t.planned_date, t.status"
        " FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id" + OPEN_PO_WHERE +
        " AND (t.status = 'blocked'"
        "   OR (t.status = 'pending' AND t.planned_date < ?))"
        " ORDER BY t.planned_date, po.code, t.name",
        (day,),
    )
    at_risk: list[Payload] = []
    for row in at_risk_rows:
        planned = v.parse_date(row["planned_date"], "planned_date")
        at_risk.append(
            {
                "po": row["po"],
                "ship_date": row["ship_date"],
                "task": row["task"],
                "owner": row["owner"],
                "planned_date": row["planned_date"],
                "status": row["status"],
                "days_overdue": max((as_of - planned).days, 0),
            }
        )
    blocked = sum(int(str(row["blocked"])) for row in tna_slippage_entries)
    overdue = sum(int(str(row["overdue"])) for row in tna_slippage_entries)
    due_soon = sum(int(str(row["due_7d"])) for row in tna_slippage_entries)
    if blocked:
        tna_slippage_verdict = "blocked_present"
    elif overdue:
        tna_slippage_verdict = "overdue_present"
    elif due_soon:
        tna_slippage_verdict = "due_soon"
    elif tna_slippage_entries:
        tna_slippage_verdict = "tna_on_track"
    else:
        tna_slippage_verdict = "no_tasks"
    return tna_slippage_verdict, {
        "as_of": day,
        "owners": len(tna_slippage_entries),
        "tasks": sum(int(str(row["tasks"])) for row in tna_slippage_entries),
        "blocked": blocked,
        "overdue": overdue,
        "due_7d": due_soon,
        "rows": tna_slippage_entries,
        "at_risk": at_risk,
    }


@board(
    "SELECT a.code, a.kind, a.status, a.new_quantity, a.new_price_cents,"  # noqa: S608
    " a.new_ship_date, substr(a.created_at, 1, 10) AS created_day,"
    " po.code AS po, po.quantity, po.unit_price_cents, po.ship_date,"
    " b.code AS buyer"
    " FROM order_amendments a"
    " JOIN purchase_orders po ON po.id = a.po_id" + dd.ORDER_BUYER_JOIN +
    " WHERE a.status IN ('proposed', 'approved')"
    " ORDER BY a.created_at, a.code",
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
)
def amendment_queue_board(
    session: Session, *, as_of: date, stale_days: int = 7
) -> dict[str, int]:
    """Open buyer amendments by age and value impact.

    A proposed amendment older than the stale threshold is a buyer
    decision the factory is still planning around; an approved
    amendment not yet applied is a decision already made that the
    order does not yet reflect. Value delta is measured against the
    order as it stands today.
    """
    return {
        "stale_after": v.require_range(
            v.parse_int(stale_days, "stale_days"), "stale_days", 0, 365
        )
    }


__all__ = ["amendment_queue_board", "booking_cutoff_board", "tna_slippage_board"]
