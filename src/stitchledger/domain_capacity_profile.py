"""Schedule capacity profile by ship week.

Cumulative capacity against the open order book by ship week is a
different question from TNA slippage: whether the factory can sew
what it has promised in the weeks it promised it. The profile
aggregates open work and daily capacity into that answer."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.dates import business_days_between
from stitchledger.domain_dispatch import daily_capacity, open_work
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session


def schedule_capacity_profile(
    session: Session, *, as_of: date, efficiency_bp: int = 8000, horizon_weeks: int = 12
) -> BoardResult:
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
    return (
        as_of,
        rows,
        verdict,
        {
            "active_lines": line_count,
            "daily_capacity_minutes": str(v.quantize(capacity)),
            "horizon_weeks": weeks,
            "total_remaining_minutes": str(v.quantize(cumulative_required)),
            "first_infeasible_week": first_infeasible,
            "max_shortfall_minutes": str(v.quantize(max_shortfall)),
            "extra_daily_minutes": str(v.quantize(extra_daily)),
            "overdue_orders": overdue,
            "beyond_horizon_orders": beyond,
            "finished_orders": finished,
        },
    )
