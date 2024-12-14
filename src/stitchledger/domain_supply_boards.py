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
