"""Schedule risk boards: TNA slippage, amendment queue, booking cutoffs.

The schedule board names open orders at risk. These boards name the
work behind the risk: which TNA owners carry overdue or blocked
tasks and how late completed tasks landed, which buyer amendments
sit stale or approved-but-unapplied with their value impact, and
which active bookings miss cutoff, sail after the ship date, or
approach cutoff short of packed quantity.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.dates import business_days_between
from stitchledger.domain_booking_risk import booking_cutoff_board
from stitchledger.domain_dispatch import daily_capacity, open_work
from stitchledger.render import Payload, board_payload, verdict_payload
from stitchledger.store import Session, row_int


def tna_slippage_board(session: Session, *, as_of: date) -> Payload:
    """TNA task slippage by owner, with overdue and blocked tasks named.

    Completion excludes waived tasks from the denominator. A done
    task with a done date after its planned date counts as late, and
    average slip is measured over late completions only, so one late
    task is not diluted by every punctual one.
    """
    day = as_of.isoformat()
    tna_slippage_rows = session.fetchall(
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
        " AVG(CASE WHEN t.status = 'done' AND t.done_date IS NOT NULL"
        "   AND t.done_date > t.planned_date"
        "   THEN julianday(t.done_date) - julianday(t.planned_date) END)"
        "   AS avg_late_days"
        " FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id"
        " WHERE po.status IN ('confirmed', 'in_production')"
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
        "SELECT po.code AS po, po.ship_date, t.name AS task,"
        " COALESCE(NULLIF(t.owner, ''), 'unassigned') AS owner,"
        " t.planned_date, t.status"
        " FROM tna_tasks t JOIN purchase_orders po ON po.id = t.po_id"
        " WHERE po.status IN ('confirmed', 'in_production')"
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
    return verdict_payload(
        tna_slippage_verdict,
        as_of=day,
        owners=len(tna_slippage_entries),
        tasks=sum(int(str(row["tasks"])) for row in tna_slippage_entries),
        blocked=blocked,
        overdue=overdue,
        due_7d=due_soon,
        rows=tna_slippage_entries,
        at_risk=at_risk,
    )


def amendment_queue_board(session: Session, *, as_of: date, stale_days: int = 7) -> Payload:
    """Open buyer amendments by age and value impact.

    A proposed amendment older than the stale threshold is a buyer
    decision the factory is still planning around; an approved
    amendment not yet applied is a decision already made that the
    order does not yet reflect. Value delta is measured against the
    order as it stands today.
    """
    stale_after = v.require_range(v.parse_int(stale_days, "stale_days"), "stale_days", 0, 365)
    amendment_queue_rows = session.fetchall(
        "SELECT a.code, a.kind, a.status, a.new_quantity, a.new_price_cents,"
        " a.new_ship_date, substr(a.created_at, 1, 10) AS created_day,"
        " po.code AS po, po.quantity, po.unit_price_cents, po.ship_date,"
        " b.code AS buyer"
        " FROM order_amendments a"
        " JOIN purchase_orders po ON po.id = a.po_id"
        " JOIN buyers b ON b.id = po.buyer_id"
        " WHERE a.status IN ('proposed', 'approved')"
        " ORDER BY a.created_at, a.code",
        (),
    )
    amendment_queue_entries: list[Payload] = []
    for row in amendment_queue_rows:
        created = v.parse_date(row["created_day"], "created_at")
        age_days = max((as_of - created).days, 0)
        kind = str(row["kind"])
        amendment_queue_quantity = row_int(row, "quantity")
        price = row_int(row, "unit_price_cents")
        if kind == "quantity":
            delta = (row_int(row, "new_quantity") - amendment_queue_quantity) * price
            shift: int | None = None
        elif kind == "price":
            delta = (row_int(row, "new_price_cents") - price) * amendment_queue_quantity
            shift = None
        else:
            delta = 0
            shift = (
                v.parse_date(row["new_ship_date"], "new_ship_date")
                - v.parse_date(row["ship_date"], "ship_date")
            ).days
        if row["status"] == "approved":
            amendment_queue_state = "approved_unapplied"
        elif age_days > stale_after:
            amendment_queue_state = "stale_proposed"
        else:
            amendment_queue_state = "fresh_proposed"
        amendment_queue_entries.append(
            {
                "code": row["code"],
                "kind": kind,
                "status": row["status"],
                "po": row["po"],
                "buyer": row["buyer"],
                "created_day": row["created_day"],
                "age_days": age_days,
                "value_delta_cents": delta,
                "ship_shift_days": shift,
                "state": amendment_queue_state,
            }
        )
    amendment_queue_entries.sort(
        key=lambda item: (
            -int(str(item["age_days"])),
            -abs(int(str(item["value_delta_cents"]))),
            str(item["code"]),
        )
    )
    stale = [row for row in amendment_queue_entries if row["state"] == "stale_proposed"]
    approved = [row for row in amendment_queue_entries if row["state"] == "approved_unapplied"]
    if stale:
        amendment_queue_verdict = "stale_amendments"
    elif approved:
        amendment_queue_verdict = "approved_unapplied"
    elif amendment_queue_entries:
        amendment_queue_verdict = "amendments_fresh"
    else:
        amendment_queue_verdict = "no_open_amendments"
    return board_payload(
        as_of,
        amendment_queue_entries,
        amendment_queue_verdict,
        stale_days=stale_after,
        open_amendments=len(amendment_queue_entries),
        proposed=sum(1 for row in amendment_queue_entries if row["status"] == "proposed"),
        approved=len(approved),
        stale=len(stale),
        net_value_delta_cents=sum(
            int(str(row["value_delta_cents"])) for row in amendment_queue_entries
        ),
        gross_value_delta_cents=sum(
            abs(int(str(row["value_delta_cents"]))) for row in amendment_queue_entries
        ),
    )


def schedule_capacity_profile(
    session: Session, *, as_of: date, efficiency_bp: int = 8000, horizon_weeks: int = 12
) -> Payload:
    """Cumulative remaining work by ship week against cumulative capacity.

    Weekly booked load can look fine while the book as a whole is
    already infeasible: work due in week three cannot use week four
    capacity. Each ship week therefore compares cumulative remaining
    standard minutes due by that week (unproduced pieces times SMV,
    from the shared open-work definition) with cumulative pooled
    capacity from as_of through that week's Sunday, counting as_of
    itself when it is a business day. The first week where required
    exceeds capacity is the infeasibility point, and the shortfall
    there prices the extra daily minutes that would have cleared it.
    Orders shipping beyond the horizon are named, never silently
    dropped, and finished orders need shipment, not capacity.
    """
    weeks = v.require_range(v.parse_int(horizon_weeks, "horizon_weeks"), "horizon_weeks", 1, 52)
    capacity, line_count = daily_capacity(session, efficiency_bp)
    monday = as_of - timedelta(days=as_of.weekday())
    buckets: dict[date, list[str]] = {monday + timedelta(weeks=o): [] for o in range(weeks)}
    minutes: dict[date, Decimal] = {week: Decimal(0) for week in buckets}
    beyond: list[str] = []
    finished: list[str] = []
    overdue: list[str] = []
    for order in open_work(session):
        if order.remaining_minutes == 0:
            finished.append(order.po)
            continue
        week = order.ship_date - timedelta(days=order.ship_date.weekday())
        if order.ship_date < as_of:
            overdue.append(order.po)
            week = monday
        if week not in buckets:
            beyond.append(order.po)
            continue
        buckets[week].append(order.po)
        minutes[week] += order.remaining_minutes
    rows: list[Payload] = []
    cumulative_required = Decimal(0)
    first_infeasible: str | None = None
    max_shortfall = Decimal(0)
    extra_daily = Decimal(0)
    tight = False
    for week in sorted(buckets):
        cumulative_required += minutes[week]
        days = business_days_between(as_of - timedelta(days=1), week + timedelta(days=6))
        cumulative_capacity = capacity * days
        slack = cumulative_capacity - cumulative_required
        load = (
            cumulative_required * 100 / cumulative_capacity if cumulative_capacity else Decimal(0)
        )
        state = "infeasible" if slack < 0 else "tight" if load > 90 else "feasible"
        if state == "tight":
            tight = True
        if state == "infeasible":
            if first_infeasible is None:
                first_infeasible = week.isoformat()
                extra_daily = -slack / days if days else Decimal(0)
            max_shortfall = max(max_shortfall, -slack)
        rows.append(
            {
                "week_start": week.isoformat(),
                "orders": buckets[week],
                "remaining_minutes": str(v.quantize(minutes[week])),
                "cumulative_required_minutes": str(v.quantize(cumulative_required)),
                "cumulative_capacity_minutes": str(v.quantize(cumulative_capacity)),
                "cumulative_slack_minutes": str(v.quantize(slack)),
                "cumulative_load_pct": str(v.quantize(load)),
                "business_days": days,
                "state": state,
            }
        )
    verdict = (
        "infeasible_present"
        if first_infeasible
        else "tight_present"
        if tight
        else "feasible_profile"
        if cumulative_required
        else "clear"
    )
    return board_payload(
        as_of,
        rows,
        verdict,
        active_lines=line_count,
        daily_capacity_minutes=str(v.quantize(capacity)),
        horizon_weeks=weeks,
        total_remaining_minutes=str(v.quantize(cumulative_required)),
        first_infeasible_week=first_infeasible,
        max_shortfall_minutes=str(v.quantize(max_shortfall)),
        extra_daily_minutes=str(v.quantize(extra_daily)),
        overdue_orders=overdue,
        beyond_horizon_orders=beyond,
        finished_orders=finished,
    )


__all__ = [
    "amendment_queue_board",
    "booking_cutoff_board",
    "schedule_capacity_profile",
    "tna_slippage_board",
]
