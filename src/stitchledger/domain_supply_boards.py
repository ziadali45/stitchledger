"""Supply and asset boards: downtime, maintenance, utilities, subcontractors.

Machines, meters and subcontract vendors sit outside the sewing
line's own ledgers, so their costs surface late. These boards pull
maintenance, meter and subcontract records into the same dated
envelope as production boards, with thresholds stated in code.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.errors import unusable
from stitchledger.render import Payload, dated_payload
from stitchledger.store import Session, row_int, row_text


def machine_downtime_pareto(session: Session, *, as_of: date, days: int = 90) -> Payload:
    """Completed maintenance downtime by machine kind, Pareto ordered.

    Downtime minutes concentrate in a few machine kinds; cumulative
    share shows how many kinds account for most lost time, which is
    where spares stocking and preventive intervals should change
    first. Breakdown and preventive downtime stay separate columns.
    """
    if not 7 <= days <= 365:
        raise unusable("out_of_range", "days must be between 7 and 365", field="days")
    downtime_rows = session.fetchall(
        "SELECT m.kind AS machine_kind, COUNT(*) AS jobs,"
        " SUM(j.downtime_minutes) AS downtime_minutes,"
        " SUM(CASE WHEN j.kind = 'breakdown' THEN j.downtime_minutes ELSE 0 END)"
        "   AS breakdown_minutes,"
        " SUM(j.cost_cents) AS maintenance_cost_cents,"
        " COUNT(DISTINCT j.machine_id) AS machines_affected"
        " FROM maintenance_jobs j JOIN machines m ON m.id = j.machine_id"
        " WHERE j.status = 'done' AND j.completed_date != ''"
        " AND j.completed_date > date(?, ?) AND j.completed_date <= ?"
        " GROUP BY m.kind ORDER BY downtime_minutes DESC, m.kind",
        (as_of.isoformat(), f"-{days} days", as_of.isoformat()),
    )
    total_downtime = sum(row_int(entry, "downtime_minutes") for entry in downtime_rows)
    pareto_entries: list[Payload] = []
    cumulative_downtime = 0
    for downtime_row in downtime_rows:
        kind_downtime = row_int(downtime_row, "downtime_minutes")
        cumulative_downtime += kind_downtime
        pareto_entries.append(
            {
                "machine_kind": downtime_row["machine_kind"],
                "jobs": row_int(downtime_row, "jobs"),
                "machines_affected": row_int(downtime_row, "machines_affected"),
                "downtime_minutes": kind_downtime,
                "breakdown_minutes": row_int(downtime_row, "breakdown_minutes"),
                "downtime_hours": v.quantize(Decimal(kind_downtime) / 60),
                "share_pct": v.percent_text(kind_downtime, total_downtime),
                "cumulative_share_pct": v.percent_text(cumulative_downtime, total_downtime),
                "maintenance_cost_cents": row_int(downtime_row, "maintenance_cost_cents"),
            }
        )
    top_share = (
        Decimal(row_int(downtime_rows[0], "downtime_minutes")) / total_downtime
        if downtime_rows and total_downtime
        else Decimal(0)
    )
    return dated_payload(
        as_of,
        days=days,
        machine_kinds=len(pareto_entries),
        total_downtime_minutes=total_downtime,
        rows=pareto_entries,
        verdict="downtime_concentrated" if top_share > Decimal("0.5") else "downtime_spread",
    )


def maintenance_overdue_board(session: Session, *, as_of: date) -> Payload:
    """Scheduled maintenance past its date, grouped by job kind.

    Overdue preventive work converts quietly into breakdowns during
    peak orders. Age is measured from the scheduled date, and the
    oldest job per kind names where the backlog started rather than
    only how large it grew.
    """
    overdue_rows = session.fetchall(
        "SELECT j.kind AS job_kind, COUNT(*) AS overdue_jobs,"
        " COUNT(DISTINCT j.machine_id) AS machines_affected,"
        " MIN(j.scheduled_date) AS oldest_scheduled,"
        " MAX(CAST(julianday(?) - julianday(j.scheduled_date) AS INTEGER)) AS max_days_overdue,"
        " SUM(CASE WHEN julianday(?) - julianday(j.scheduled_date) > 30 THEN 1 ELSE 0 END)"
        "   AS jobs_over_month"
        " FROM maintenance_jobs j"
        " WHERE j.status IN ('scheduled', 'in_progress') AND j.scheduled_date < ?"
        " GROUP BY j.kind ORDER BY overdue_jobs DESC, j.kind",
        (as_of.isoformat(), as_of.isoformat(), as_of.isoformat()),
    )
    overdue_entries: list[Payload] = []
    for overdue_row in overdue_rows:
        overdue_entries.append(
            {
                "job_kind": overdue_row["job_kind"],
                "overdue_jobs": row_int(overdue_row, "overdue_jobs"),
                "machines_affected": row_int(overdue_row, "machines_affected"),
                "oldest_scheduled": overdue_row["oldest_scheduled"],
                "max_days_overdue": row_int(overdue_row, "max_days_overdue"),
                "jobs_over_month": row_int(overdue_row, "jobs_over_month"),
            }
        )
    total_overdue = sum(int(str(entry["overdue_jobs"])) for entry in overdue_entries)
    over_month = sum(int(str(entry["jobs_over_month"])) for entry in overdue_entries)
    return dated_payload(
        as_of,
        job_kinds=len(overdue_entries),
        overdue_jobs=total_overdue,
        jobs_over_month=over_month,
        rows=overdue_entries,
        verdict="maintenance_backlogged" if over_month else "maintenance_current",
    )


def utility_cost_board(session: Session, *, as_of: date, days: int = 30) -> Payload:
    """Metered utility consumption and cost by kind over a window.

    Electricity, water, gas and diesel bill on different units, so
    consumption stays per kind while cost share compares them.
    Void readings are excluded; a kind with no readings in the
    window is absent rather than reported as zero use.
    """
    if not 1 <= days <= 366:
        raise unusable("out_of_range", "days must be between 1 and 366", field="days")
    utility_rows = session.fetchall(
        "SELECT m.kind AS utility_kind, m.unit, COUNT(*) AS readings,"
        " COUNT(DISTINCT m.id) AS meters,"
        " SUM(CAST(r.consumption AS REAL)) AS consumption,"
        " SUM(r.cost_cents) AS cost_cents"
        " FROM meter_readings r JOIN utility_meters m ON m.id = r.meter_id"
        " WHERE r.status = 'recorded' AND r.reading_date > date(?, ?)"
        " AND r.reading_date <= ?"
        " GROUP BY m.kind, m.unit ORDER BY cost_cents DESC, m.kind",
        (as_of.isoformat(), f"-{days} days", as_of.isoformat()),
    )
    total_cost = sum(row_int(entry, "cost_cents") for entry in utility_rows)
    utility_entries: list[Payload] = []
    for utility_row in utility_rows:
        kind_cost = row_int(utility_row, "cost_cents")
        consumption = Decimal(str(utility_row["consumption"] or 0))
        utility_entries.append(
            {
                "utility_kind": utility_row["utility_kind"],
                "unit": utility_row["unit"],
                "meters": row_int(utility_row, "meters"),
                "readings": row_int(utility_row, "readings"),
                "consumption": v.quantize(consumption, "0.0001"),
                "cost_cents": kind_cost,
                "cost_share_pct": v.percent_text(kind_cost, total_cost),
                "cost_per_day_cents": v.quantize(Decimal(kind_cost) / days),
            }
        )
    return dated_payload(
        as_of,
        days=days,
        utility_kinds=len(utility_entries),
        total_cost_cents=total_cost,
        rows=utility_entries,
        verdict="utility_cost_recorded" if utility_entries else "no_meter_readings",
    )


def subcontractor_performance_board(session: Session, *, as_of: date) -> Payload:
    """Subcontract vendor yield, rejection and overdue open quantity.

    Embroidery, washing and printing vendors hold work in progress
    the factory cannot see; received and rejected quantities give
    yield, while open orders past due date name the vendors whose
    delay will land on the shipment plan.
    """
    vendor_rows = session.fetchall(
        "SELECT vendor, COUNT(*) AS orders, SUM(quantity) AS sent_qty,"
        " SUM(received_qty) AS received_qty, SUM(rejected_qty) AS rejected_qty,"
        " SUM(quantity * rate_cents_per_piece) AS order_value_cents,"
        " SUM(CASE WHEN status IN ('sent', 'partially_received') AND due_date < ?"
        "     THEN quantity - received_qty ELSE 0 END) AS overdue_open_qty,"
        " SUM(CASE WHEN status IN ('sent', 'partially_received') AND due_date < ?"
        "     THEN 1 ELSE 0 END) AS overdue_orders"
        " FROM subcontract_orders WHERE status != 'cancelled'"
        " GROUP BY vendor ORDER BY overdue_open_qty DESC, vendor",
        (as_of.isoformat(), as_of.isoformat()),
    )
    vendor_entries: list[Payload] = []
    for vendor_row in vendor_rows:
        sent_qty = row_int(vendor_row, "sent_qty")
        received_qty = row_int(vendor_row, "received_qty")
        rejected_qty = row_int(vendor_row, "rejected_qty")
        vendor_entries.append(
            {
                "vendor": row_text(vendor_row, "vendor"),
                "orders": row_int(vendor_row, "orders"),
                "sent_qty": sent_qty,
                "received_qty": received_qty,
                "rejected_qty": rejected_qty,
                "received_pct": v.percent_text(received_qty, sent_qty),
                "reject_pct_of_received": v.percent_text(rejected_qty, received_qty)
                if received_qty
                else None,
                "overdue_orders": row_int(vendor_row, "overdue_orders"),
                "overdue_open_qty": row_int(vendor_row, "overdue_open_qty"),
                "order_value_cents": row_int(vendor_row, "order_value_cents"),
            }
        )
    overdue_qty = sum(int(str(entry["overdue_open_qty"])) for entry in vendor_entries)
    return dated_payload(
        as_of,
        vendors=len(vendor_entries),
        overdue_open_qty=overdue_qty,
        rows=vendor_entries,
        verdict="subcontract_overdue" if overdue_qty else "subcontract_current",
    )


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
