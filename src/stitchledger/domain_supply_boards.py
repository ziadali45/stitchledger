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
from stitchledger.boards import board
from stitchledger.errors import out_of_range
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session, row_int


def machine_downtime_pareto(session: Session, *, as_of: date, days: int = 90) -> BoardResult:
    """Completed maintenance downtime by machine kind, Pareto ordered.

    Downtime minutes concentrate in a few machine kinds; cumulative
    share shows how many kinds account for most lost time, which is
    where spares stocking and preventive intervals should change
    first. Breakdown and preventive downtime stay separate columns.
    """
    if not 7 <= days <= 365:
        raise out_of_range("days must be between 7 and 365", field="days")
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
    return board_payload(
        as_of,
        pareto_entries,
        "downtime_concentrated" if top_share > Decimal("0.5") else "downtime_spread",
        days=days,
        machine_kinds=len(pareto_entries),
        total_downtime_minutes=total_downtime,
    )


@board(
    "SELECT j.kind AS job_kind, COUNT(*) AS overdue_jobs,"
    " COUNT(DISTINCT j.machine_id) AS machines_affected,"
    " MIN(j.scheduled_date) AS oldest_scheduled,"
    " MAX(CAST(julianday(?) - julianday(j.scheduled_date) AS INTEGER)) AS max_days_overdue,"
    " SUM(CASE WHEN julianday(?) - julianday(j.scheduled_date) > 30 THEN 1 ELSE 0 END)"
    "   AS jobs_over_month"
    " FROM maintenance_jobs j"
    " WHERE j.status IN ('scheduled', 'in_progress') AND j.scheduled_date < ?"
    " GROUP BY j.kind ORDER BY overdue_jobs DESC, j.kind",
    "job_kind; overdue_jobs; machines_affected; oldest_scheduled;"
    " max_days_overdue; jobs_over_month",
    "'maintenance_backlogged' if total('jobs_over_month')"
    " else 'maintenance_current'",
    "job_kinds=len(entries); overdue_jobs=total('overdue_jobs');"
    " jobs_over_month=total('jobs_over_month')",
    params=("as_of", "as_of", "as_of"),
)
def maintenance_overdue_board(session: Session, *, as_of: date) -> None:
    """Scheduled maintenance past its date, grouped by job kind.

    Overdue preventive work converts quietly into breakdowns during
    peak orders. Age is measured from the scheduled date, and the
    oldest job per kind names where the backlog started rather than
    only how large it grew.
    """


@board(
    "SELECT m.kind AS utility_kind, m.unit, COUNT(*) AS readings,"
    " COUNT(DISTINCT m.id) AS meters,"
    " dec_sum(r.consumption) AS consumption,"
    " SUM(r.cost_cents) AS cost_cents"
    " FROM meter_readings r JOIN utility_meters m ON m.id = r.meter_id"
    " WHERE r.status = 'recorded' AND r.reading_date > date(?, ?)"
    " AND r.reading_date <= ?"
    " GROUP BY m.kind, m.unit ORDER BY cost_cents DESC, m.kind",
    "utility_kind; unit; meters; readings;"
    " consumption=q(dec(consumption or 0), '0.0001'); cost_cents;"
    " cost_share_pct=pct_text(cost_cents, total_cost_cents);"
    " cost_per_day_cents=q(cost_cents / days)",
    "'utility_cost_recorded' if entries else 'no_meter_readings'",
    "days=days; utility_kinds=len(entries);"
    " total_cost_cents=total('cost_cents')",
    params=("as_of", "window_modifier", "as_of"),
)
def utility_cost_board(
    session: Session, *, as_of: date, days: int = 30
) -> dict[str, object]:
    """Metered utility consumption and cost by kind over a window.

    Electricity, water, gas and diesel bill on different units, so
    consumption stays per kind while cost share compares them.
    Void readings are excluded; a kind with no readings in the
    window is absent rather than reported as zero use.
    """
    if not 1 <= days <= 366:
        raise out_of_range("days must be between 1 and 366", field="days")
    return {"window_modifier": f"-{days} days"}


@board(
    "SELECT vendor, COUNT(*) AS orders, SUM(quantity) AS sent_qty,"
    " SUM(received_qty) AS received_qty, SUM(rejected_qty) AS rejected_qty,"
    " SUM(quantity * rate_cents_per_piece) AS order_value_cents,"
    " SUM(CASE WHEN status IN ('sent', 'partially_received') AND due_date < ?"
    "     THEN quantity - received_qty ELSE 0 END) AS overdue_open_qty,"
    " SUM(CASE WHEN status IN ('sent', 'partially_received') AND due_date < ?"
    "     THEN 1 ELSE 0 END) AS overdue_orders"
    " FROM subcontract_orders WHERE status != 'cancelled'"
    " GROUP BY vendor ORDER BY overdue_open_qty DESC, vendor",
    "vendor; orders; sent_qty; received_qty; rejected_qty;"
    " received_pct=pct_text(received_qty, sent_qty);"
    " reject_pct_of_received=pct_text(rejected_qty, received_qty)"
    " if received_qty else None;"
    " overdue_orders; overdue_open_qty; order_value_cents",
    "'subcontract_overdue' if total('overdue_open_qty')"
    " else 'subcontract_current'",
    "vendors=len(entries); overdue_open_qty=total('overdue_open_qty')",
    params=("as_of", "as_of"),
)
def subcontractor_performance_board(session: Session, *, as_of: date) -> None:
    """Subcontract vendor yield, rejection and overdue open quantity.

    Embroidery, washing and printing vendors hold work in progress
    the factory cannot see; received and rejected quantities give
    yield, while open orders past due date name the vendors whose
    delay will land on the shipment plan.
    """
