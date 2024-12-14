"""Trade boards: freight quotes, booking cutoffs, LC milestones, penalties.

Export trade runs on validity dates and claim deadlines: quotes
expire, cutoffs pass, LC milestones go unclaimed and penalty
accruals convert into debit notes. These boards keep those clocks
in one dated envelope beside the production boards.
"""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.errors import unusable
from stitchledger.render import Payload, dated_payload
from stitchledger.store import Session, row_int


def freight_quote_board(session: Session, *, as_of: date, expiring_days: int = 14) -> Payload:
    """Active freight quotes by lane and method with rate spread.

    The cheapest quote on a lane is only usable while valid; spread
    between cheapest and dearest active rate prices carrier choice,
    and quotes expiring inside the window are counted before the
    lane goes unpriced mid-booking.
    """
    if not 0 <= expiring_days <= 180:
        raise unusable(
            "out_of_range", "expiring_days must be between 0 and 180", field="expiring_days"
        )
    quote_rows = session.fetchall(
        "SELECT origin, destination, method, COUNT(*) AS quotes,"
        " COUNT(DISTINCT carrier) AS carriers,"
        " MIN(rate_cents_per_cbm) AS cheapest_rate_cents,"
        " MAX(rate_cents_per_cbm) AS dearest_rate_cents,"
        " MIN(transit_days) AS fastest_transit_days,"
        " SUM(CASE WHEN valid_until >= ? AND valid_until <= date(?, ?) THEN 1 ELSE 0 END)"
        "   AS expiring_soon,"
        " SUM(CASE WHEN valid_until < ? THEN 1 ELSE 0 END) AS already_expired"
        " FROM freight_quotes WHERE status = 'active'"
        " GROUP BY origin, destination, method"
        " ORDER BY origin, destination, method",
        (as_of.isoformat(), as_of.isoformat(), f"+{expiring_days} days", as_of.isoformat()),
    )
    quote_entries: list[Payload] = []
    for quote_row in quote_rows:
        cheapest = row_int(quote_row, "cheapest_rate_cents")
        dearest = row_int(quote_row, "dearest_rate_cents")
        quote_entries.append(
            {
                "origin": quote_row["origin"],
                "destination": quote_row["destination"],
                "method": quote_row["method"],
                "quotes": row_int(quote_row, "quotes"),
                "carriers": row_int(quote_row, "carriers"),
                "cheapest_rate_cents_per_cbm": cheapest,
                "dearest_rate_cents_per_cbm": dearest,
                "spread_pct": v.percent_text(dearest - cheapest, cheapest) if cheapest else None,
                "fastest_transit_days": row_int(quote_row, "fastest_transit_days"),
                "expiring_soon": row_int(quote_row, "expiring_soon"),
                "already_expired": row_int(quote_row, "already_expired"),
            }
        )
    expired = sum(int(str(entry["already_expired"])) for entry in quote_entries)
    return dated_payload(
        as_of,
        expiring_days=expiring_days,
        lanes=len(quote_entries),
        already_expired=expired,
        rows=quote_entries,
        verdict="quotes_stale" if expired else "quotes_current",
    )


def booking_cutoff_board(session: Session, *, as_of: date, horizon_days: int = 21) -> Payload:
    """Open bookings whose cargo cutoff falls inside the horizon.

    Cutoff, not sailing date, is the factory's deadline: cartons
    must be packed, inspected and trucked before it. Bookings are
    grouped by carrier and method with the nearest cutoff named,
    and overdue cutoffs on unshipped bookings count separately.
    """
    if not 1 <= horizon_days <= 180:
        raise unusable(
            "out_of_range", "horizon_days must be between 1 and 180", field="horizon_days"
        )
    booking_rows = session.fetchall(
        "SELECT carrier, method, COUNT(*) AS bookings,"
        " COUNT(DISTINCT po_id) AS orders,"
        " MIN(cutoff_date) AS nearest_cutoff,"
        " SUM(CASE WHEN cutoff_date < ? THEN 1 ELSE 0 END) AS cutoff_passed,"
        " SUM(CASE WHEN cutoff_date >= ? AND cutoff_date <= date(?, '+7 days') THEN 1 ELSE 0 END)"
        "   AS cutoff_within_week"
        " FROM shipment_bookings"
        " WHERE status IN ('booked', 'confirmed')"
        " AND cutoff_date <= date(?, ?)"
        " GROUP BY carrier, method ORDER BY nearest_cutoff, carrier, method",
        (
            as_of.isoformat(),
            as_of.isoformat(),
            as_of.isoformat(),
            as_of.isoformat(),
            f"+{horizon_days} days",
        ),
    )
    booking_entries: list[Payload] = []
    for booking_row in booking_rows:
        booking_entries.append(
            {
                "carrier": booking_row["carrier"],
                "method": booking_row["method"],
                "bookings": row_int(booking_row, "bookings"),
                "orders": row_int(booking_row, "orders"),
                "nearest_cutoff": booking_row["nearest_cutoff"],
                "cutoff_passed": row_int(booking_row, "cutoff_passed"),
                "cutoff_within_week": row_int(booking_row, "cutoff_within_week"),
            }
        )
    passed = sum(int(str(entry["cutoff_passed"])) for entry in booking_entries)
    within_week = sum(int(str(entry["cutoff_within_week"])) for entry in booking_entries)
    return dated_payload(
        as_of,
        horizon_days=horizon_days,
        carrier_methods=len(booking_entries),
        cutoff_passed=passed,
        cutoff_within_week=within_week,
        rows=booking_entries,
        verdict="cutoff_missed" if passed else "cutoffs_ahead",
    )


def lc_milestone_board(session: Session, *, as_of: date, horizon_days: int = 30) -> Payload:
    """Unpaid letter-of-credit milestones due inside the horizon, by order.

    Milestone cash follows documents and shipment events; overdue
    milestones are money earned but not claimed. Amounts group by
    purchase order so merchandising chases the largest claim first.
    """
    if not 1 <= horizon_days <= 366:
        raise unusable(
            "out_of_range", "horizon_days must be between 1 and 366", field="horizon_days"
        )
    milestone_rows = session.fetchall(
        "SELECT po.code AS po, COUNT(*) AS milestones,"
        " SUM(m.amount_cents) AS amount_cents,"
        " SUM(CASE WHEN m.due_date < ? THEN m.amount_cents ELSE 0 END) AS overdue_cents,"
        " MIN(m.due_date) AS earliest_due,"
        " SUM(CASE WHEN m.status = 'claimed' THEN m.amount_cents ELSE 0 END) AS claimed_cents"
        " FROM lc_milestones m JOIN purchase_orders po ON po.id = m.po_id"
        " WHERE m.status IN ('pending', 'due', 'claimed', 'overdue')"
        " AND m.due_date <= date(?, ?)"
        " GROUP BY po.code ORDER BY overdue_cents DESC, po.code",
        (as_of.isoformat(), as_of.isoformat(), f"+{horizon_days} days"),
    )
    milestone_entries: list[Payload] = []
    for milestone_row in milestone_rows:
        milestone_entries.append(
            {
                "po": milestone_row["po"],
                "milestones": row_int(milestone_row, "milestones"),
                "amount_cents": row_int(milestone_row, "amount_cents"),
                "overdue_cents": row_int(milestone_row, "overdue_cents"),
                "claimed_cents": row_int(milestone_row, "claimed_cents"),
                "earliest_due": milestone_row["earliest_due"],
            }
        )
    overdue_amount = sum(int(str(entry["overdue_cents"])) for entry in milestone_entries)
    return dated_payload(
        as_of,
        horizon_days=horizon_days,
        orders=len(milestone_entries),
        overdue_cents=overdue_amount,
        rows=milestone_entries,
        verdict="lc_claims_overdue" if overdue_amount else "lc_claims_current",
    )


def penalty_exposure_board(session: Session, *, as_of: date) -> Payload:
    """Late-delivery penalty accruals and debit notes outstanding by order.

    Accruals estimate exposure week by week; debit notes convert it
    into deductions buyers actually take. Outstanding exposure adds
    still-accrued amounts to unpaid debit-note balances; invoiced
    accruals are excluded because the debit note already carries
    them, and waived amounts stay visible but out of the total.
    """
    exposure_rows = session.fetchall(
        "SELECT po.code AS po,"
        " COALESCE((SELECT SUM(a.amount_cents) FROM penalty_accruals a"
        "   WHERE a.po_id = po.id AND a.status = 'accrued'), 0)"
        "   AS accrued_cents,"
        " COALESCE((SELECT SUM(a.amount_cents) FROM penalty_accruals a"
        "   WHERE a.po_id = po.id AND a.status = 'waived'), 0) AS waived_cents,"
        " COALESCE((SELECT MAX(a.days_late) FROM penalty_accruals a"
        "   WHERE a.po_id = po.id), 0) AS max_days_late,"
        " COALESCE((SELECT SUM(d.amount_cents - d.paid_cents) FROM debit_notes d"
        "   WHERE d.po_id = po.id AND d.status IN ('issued', 'accepted', 'disputed')), 0)"
        "   AS debit_outstanding_cents,"
        " COALESCE((SELECT COUNT(*) FROM debit_notes d"
        "   WHERE d.po_id = po.id AND d.status = 'disputed'), 0) AS disputed_notes"
        " FROM purchase_orders po"
        " WHERE EXISTS (SELECT 1 FROM penalty_accruals a WHERE a.po_id = po.id)"
        "    OR EXISTS (SELECT 1 FROM debit_notes d WHERE d.po_id = po.id)"
        " ORDER BY accrued_cents + debit_outstanding_cents DESC, po.code",
        (),
    )
    exposure_entries: list[Payload] = []
    for exposure_row in exposure_rows:
        accrued = row_int(exposure_row, "accrued_cents")
        debit_outstanding = row_int(exposure_row, "debit_outstanding_cents")
        exposure_entries.append(
            {
                "po": exposure_row["po"],
                "accrued_cents": accrued,
                "waived_cents": row_int(exposure_row, "waived_cents"),
                "max_days_late": row_int(exposure_row, "max_days_late"),
                "debit_outstanding_cents": debit_outstanding,
                "disputed_notes": row_int(exposure_row, "disputed_notes"),
                "total_exposure_cents": accrued + debit_outstanding,
            }
        )
    total_exposure = sum(int(str(entry["total_exposure_cents"])) for entry in exposure_entries)
    return dated_payload(
        as_of,
        orders=len(exposure_entries),
        total_exposure_cents=total_exposure,
        rows=exposure_entries,
        verdict="penalty_exposure_open" if total_exposure else "penalty_exposure_clear",
    )
