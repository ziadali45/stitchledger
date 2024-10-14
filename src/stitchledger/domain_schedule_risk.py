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

from stitchledger import validate as v
from stitchledger.render import Payload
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
            state = "blocked_present"
        elif row_int(row, "overdue"):
            state = "overdue_present"
        elif row_int(row, "due_7d"):
            state = "due_soon"
        else:
            state = "on_track"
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
                "state": state,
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
        verdict = "blocked_present"
    elif overdue:
        verdict = "overdue_present"
    elif due_soon:
        verdict = "due_soon"
    elif tna_slippage_entries:
        verdict = "tna_on_track"
    else:
        verdict = "no_tasks"
    return {
        "as_of": day,
        "owners": len(tna_slippage_entries),
        "tasks": sum(int(str(row["tasks"])) for row in tna_slippage_entries),
        "blocked": blocked,
        "overdue": overdue,
        "due_7d": due_soon,
        "rows": tna_slippage_entries,
        "at_risk": at_risk,
        "verdict": verdict,
    }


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
        quantity = row_int(row, "quantity")
        price = row_int(row, "unit_price_cents")
        if kind == "quantity":
            delta = (row_int(row, "new_quantity") - quantity) * price
            shift: int | None = None
        elif kind == "price":
            delta = (row_int(row, "new_price_cents") - price) * quantity
            shift = None
        else:
            delta = 0
            shift = (
                v.parse_date(row["new_ship_date"], "new_ship_date")
                - v.parse_date(row["ship_date"], "ship_date")
            ).days
        if row["status"] == "approved":
            state = "approved_unapplied"
        elif age_days > stale_after:
            state = "stale_proposed"
        else:
            state = "fresh_proposed"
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
                "state": state,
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
        verdict = "stale_amendments"
    elif approved:
        verdict = "approved_unapplied"
    elif amendment_queue_entries:
        verdict = "amendments_fresh"
    else:
        verdict = "no_open_amendments"
    return {
        "as_of": as_of.isoformat(),
        "stale_days": stale_after,
        "open_amendments": len(amendment_queue_entries),
        "proposed": sum(1 for row in amendment_queue_entries if row["status"] == "proposed"),
        "approved": len(approved),
        "stale": len(stale),
        "net_value_delta_cents": sum(
            int(str(row["value_delta_cents"])) for row in amendment_queue_entries
        ),
        "gross_value_delta_cents": sum(
            abs(int(str(row["value_delta_cents"]))) for row in amendment_queue_entries
        ),
        "rows": amendment_queue_entries,
        "verdict": verdict,
    }


def booking_cutoff_board(session: Session, *, as_of: date, horizon_days: int = 14) -> Payload:
    """Active bookings against cutoff, ship date and packed quantity.

    A booked or confirmed booking past cutoff has missed its vessel
    whether or not anyone cancelled it. An ETD after the order ship
    date is late by construction. Loaded bookings are past the
    cutoff question and report as loaded.
    """
    horizon = v.require_range(v.parse_int(horizon_days, "horizon_days"), "horizon_days", 0, 365)
    booking_cutoff_rows = session.fetchall(
        "SELECT bk.code AS booking, bk.carrier, bk.method, bk.etd, bk.eta,"
        " bk.cutoff_date, bk.status, po.code AS po, po.quantity, po.ship_date,"
        " COALESCE((SELECT SUM(c.quantity) FROM cartons c WHERE c.po_id = po.id"
        "   AND c.status IN ('packed', 'labelled', 'shipped')), 0) AS packed"
        " FROM shipment_bookings bk JOIN purchase_orders po ON po.id = bk.po_id"
        " WHERE bk.status IN ('booked', 'confirmed', 'loaded')"
        " ORDER BY bk.cutoff_date, bk.code",
        (),
    )
    booking_cutoff_entries: list[Payload] = []
    for row in booking_cutoff_rows:
        cutoff = v.parse_date(row["cutoff_date"], "cutoff_date")
        etd = v.parse_date(row["etd"], "etd")
        eta = v.parse_date(row["eta"], "eta")
        ship_date = v.parse_date(row["ship_date"], "ship_date")
        quantity = row_int(row, "quantity")
        packed = row_int(row, "packed")
        days_to_cutoff = (cutoff - as_of).days
        if row["status"] in ("booked", "confirmed") and days_to_cutoff < 0:
            state = "cutoff_missed"
        elif etd > ship_date:
            state = "etd_after_ship"
        elif row["status"] in ("booked", "confirmed") and days_to_cutoff <= 3 and packed < quantity:
            state = "cutoff_imminent"
        elif row["status"] == "loaded":
            state = "loaded"
        elif days_to_cutoff <= horizon:
            state = "cutoff_within_horizon"
        else:
            state = "booked_ok"
        booking_cutoff_entries.append(
            {
                "booking": row["booking"],
                "po": row["po"],
                "carrier": row["carrier"],
                "method": row["method"],
                "status": row["status"],
                "cutoff_date": row["cutoff_date"],
                "etd": row["etd"],
                "eta": row["eta"],
                "ship_date": row["ship_date"],
                "days_to_cutoff": days_to_cutoff,
                "days_to_etd": (etd - as_of).days,
                "transit_days": (eta - etd).days,
                "ship_gap_days": (ship_date - etd).days,
                "quantity": quantity,
                "packed": packed,
                "packed_pct": v.percent_text(packed, quantity),
                "state": state,
            }
        )
    states = {str(row["state"]) for row in booking_cutoff_entries}
    if "cutoff_missed" in states:
        verdict = "cutoff_missed_present"
    elif "etd_after_ship" in states:
        verdict = "etd_after_ship_present"
    elif "cutoff_imminent" in states:
        verdict = "cutoff_imminent_present"
    elif booking_cutoff_entries:
        verdict = "bookings_ready"
    else:
        verdict = "no_active_bookings"
    return {
        "as_of": as_of.isoformat(),
        "horizon_days": horizon_days,
        "active_bookings": len(booking_cutoff_entries),
        "cutoff_missed": sum(
            1 for row in booking_cutoff_entries if row["state"] == "cutoff_missed"
        ),
        "cutoff_imminent": sum(
            1 for row in booking_cutoff_entries if row["state"] == "cutoff_imminent"
        ),
        "etd_after_ship": sum(
            1 for row in booking_cutoff_entries if row["state"] == "etd_after_ship"
        ),
        "rows": booking_cutoff_entries,
        "verdict": verdict,
    }
