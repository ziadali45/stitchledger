"""Expedite planning for open orders behind the dispatch board.

The dispatch board names which orders are tight; the expedite plan
prices the overtime and sequencing needed to recover them. It
reads the same open-work and daily-capacity homes the board uses."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.domain_dispatch import daily_capacity, open_work, ratio_text
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session


def expedite_plan(
    session: Session, *, as_of: date, efficiency_bp: int = 8000, overtime_bp: int = 0
) -> BoardResult:
    """Capacity uplift each expedite order needs to still ship on time.

    For an order whose critical ratio is below one, the shortfall is
    the remaining minutes the pooled capacity cannot cover before the
    ship date. The required uplift is that shortfall as a share of
    the capacity available in the window; the stated overtime is
    judged against the worst order, since overtime is factory-wide.
    An order already past its ship date has no window: it is reported
    as overdue with no uplift figure rather than a fictional one.
    """
    capacity_per_day, line_count = daily_capacity(session, efficiency_bp)
    overtime = v.bp_range(overtime_bp, "overtime_bp")
    expedite_plan_rows: list[Payload] = []
    worst_uplift: Decimal | None = None
    overdue: list[str] = []
    for order in open_work(session):
        ratio = order.critical_ratio(as_of, capacity_per_day)
        if ratio is None or ratio >= 1:
            continue
        days_left = order.days_left(as_of)
        if days_left <= 0:
            overdue.append(order.po)
            expedite_plan_rows.append(
                {
                    "po": order.po,
                    "buyer": order.buyer,
                    "ship_date": order.ship_date.isoformat(),
                    "remaining_minutes": str(v.quantize(order.remaining_minutes, "0.01")),
                    "business_days_left": days_left,
                    "critical_ratio": ratio_text(ratio),
                    "shortfall_minutes": str(v.quantize(order.remaining_minutes, "0.01")),
                    "required_uplift_bp": None,
                    "state": "overdue",
                }
            )
            continue
        window_capacity = capacity_per_day * days_left
        shortfall = order.remaining_minutes - window_capacity
        uplift_bp = shortfall * 10000 / window_capacity
        if worst_uplift is None or uplift_bp > worst_uplift:
            worst_uplift = uplift_bp
        expedite_plan_rows.append(
            {
                "po": order.po,
                "buyer": order.buyer,
                "ship_date": order.ship_date.isoformat(),
                "remaining_minutes": str(v.quantize(order.remaining_minutes, "0.01")),
                "business_days_left": days_left,
                "critical_ratio": ratio_text(ratio),
                "shortfall_minutes": str(v.quantize(shortfall, "0.01")),
                "required_uplift_bp": int(uplift_bp.to_integral_value(ROUND_CEILING)),
                "state": "recoverable" if Decimal(overtime) >= uplift_bp else "short",
            }
        )
    expedite_plan_rows.sort(key=lambda row: (str(row["ship_date"]), str(row["po"])))
    if overdue:
        expedite_plan_verdict = "overdue_present"
    elif not expedite_plan_rows:
        expedite_plan_verdict = "no_expedite"
    elif worst_uplift is not None and Decimal(overtime) >= worst_uplift:
        expedite_plan_verdict = "covered_by_overtime"
    else:
        expedite_plan_verdict = "overtime_short"
    return (
        as_of,
        expedite_plan_rows,
        expedite_plan_verdict,
        {
            "active_lines": line_count,
            "daily_capacity_minutes": str(v.quantize(capacity_per_day, "0.01")),
            "overtime_bp": overtime,
            "expedite_orders": len(expedite_plan_rows),
            "overdue_orders": overdue,
            "worst_required_uplift_bp": None
            if worst_uplift is None
            else int(worst_uplift.to_integral_value(ROUND_CEILING)),
        },
    )
