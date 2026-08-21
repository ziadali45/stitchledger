"""Monthly capacity forecast: order book against line capacity.

The weekly capacity profile answers whether promised work fits the
weeks it ships in. Planning asks the coarser question a season
ahead: month by month, how full is the book against pooled line
capacity, which month is the bottleneck, and what happens if
forecast (unconfirmed) demand lands on top of the confirmed book?

Each horizon month therefore states booked remaining standard
minutes (unproduced pieces times SMV, from the shared open-work
definition, grouped by ship month), the stated ``forecast``
standard minutes simulated into every month, their exact sum, and
pooled capacity for that month's business days at the stated
efficiency. Monthly load names the bottleneck -- the fullest month,
earliest on a tie -- while cumulative required against cumulative
capacity decides feasibility, because work due in a later month can
be sewn in an earlier month's slack but never the reverse. The
baseline bottleneck (booked work alone) is stated beside the
simulated one, so the forecast's effect is measured, not asserted.
Nothing is written: a forecast is a question about the plan, and
the simulation differs from the baseline by exactly the stated
forecast minutes in each month.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.dates import business_days_between
from stitchledger.domain_dispatch import daily_capacity, open_work
from stitchledger.render import Payload, board_payload
from stitchledger.store import Session


def _month_start(day: date) -> date:
    return day.replace(day=1)


def _add_months(start: date, months: int) -> date:
    index = start.year * 12 + (start.month - 1) + months
    return date(index // 12, index % 12 + 1, 1)


def _load(required: Decimal, capacity: Decimal) -> Decimal | None:
    """Load percent, or None when capacity is zero and work remains.

    Zero capacity with no work is a clear month (0 percent); zero
    capacity with work has no finite load, and stating one would
    invent a number the arithmetic does not contain.
    """
    if capacity:
        return required * 100 / capacity
    return Decimal(0) if not required else None


def _state(load: Decimal | None) -> str:
    if load is None or load > 100:
        return "infeasible"
    return "tight" if load > 90 else "feasible"


def _bottleneck(months: list[dict[str, object]], loads: list[Decimal | None]) -> str | None:
    """Fullest month by load, earliest on a tie; None when all clear.

    A month with work but no capacity outranks every finite load.
    Months with no required work never claim the bottleneck, so an
    empty book answers None rather than naming an arbitrary month.
    """
    best: int | None = None
    for index, load in enumerate(loads):
        required = months[index]["_required"]
        assert isinstance(required, Decimal)
        if not required:
            continue
        if best is None:
            best = index
            continue
        best_load = loads[best]
        if best_load is not None and (load is None or load > best_load):
            best = index
    return str(months[best]["month"]) if best is not None else None


def capacity_forecast(
    session: Session,
    *,
    as_of: date,
    efficiency_bp: int = 8000,
    horizon_months: int = 6,
    forecast: str = "0",
) -> Payload:
    """Order book vs line capacity by month, with forecast simulation.

    ``forecast`` is hypothetical standard minutes added to every
    horizon month -- unconfirmed demand at a stated monthly rate --
    parsed and summed as an exact Decimal, never a float. Overdue
    work folds into the first month (it is due now, whatever its
    ship date said) and is named; work shipping beyond the horizon
    and finished orders are named, never silently dropped. The
    first month's capacity counts business days from ``as_of``
    itself; later months count their whole month.
    """
    horizon = v.require_range(
        v.parse_int(horizon_months, "horizon_months"), "horizon_months", 1, 24
    )
    forecast_minutes = v.decimal_range(forecast, "forecast", "0", "1000000000000", allow_zero=True)
    capacity, line_count = daily_capacity(session, efficiency_bp)
    first = _month_start(as_of)
    horizon_end = _add_months(first, horizon)

    months: list[dict[str, object]] = []
    for offset in range(horizon):
        start = _add_months(first, offset)
        end = _add_months(first, offset + 1) - timedelta(days=1)
        window_start = max(start, as_of)
        days = business_days_between(window_start - timedelta(days=1), end)
        months.append(
            {
                "month": f"{start.year:04d}-{start.month:02d}",
                "month_start": start.isoformat(),
                "month_end": end.isoformat(),
                "business_days": days,
                "_booked": Decimal(0),
                "_pieces": 0,
                "_orders": [],
                "_capacity": capacity * days,
            }
        )

    overdue: list[str] = []
    beyond: list[str] = []
    finished: list[str] = []
    for order in open_work(session):
        if order.remaining_minutes == 0:
            finished.append(order.po)
            continue
        if order.ship_date >= horizon_end:
            beyond.append(order.po)
            continue
        if order.ship_date < as_of:
            overdue.append(order.po)
            index = 0
        else:
            index = (order.ship_date.year - first.year) * 12 + (order.ship_date.month - first.month)
        month = months[index]
        booked = month["_booked"]
        pieces = month["_pieces"]
        orders = month["_orders"]
        assert isinstance(booked, Decimal) and isinstance(pieces, int)
        assert isinstance(orders, list)
        month["_booked"] = booked + order.remaining_minutes
        month["_pieces"] = pieces + order.remaining_pieces
        orders.append(order.po)

    rows: list[Payload] = []
    loads: list[Decimal | None] = []
    baseline_loads: list[Decimal | None] = []
    cumulative_required = Decimal(0)
    cumulative_capacity = Decimal(0)
    cumulative_days = 0
    first_infeasible: str | None = None
    max_shortfall = Decimal(0)
    extra_daily = Decimal(0)
    any_tight = False
    for month in months:
        booked = month["_booked"]
        month_capacity = month["_capacity"]
        month_days = month["business_days"]
        assert isinstance(booked, Decimal) and isinstance(month_capacity, Decimal)
        assert isinstance(month_days, int)
        required = booked + forecast_minutes
        month["_required"] = required
        load = _load(required, month_capacity)
        baseline_loads.append(_load(booked, month_capacity))
        loads.append(load)
        cumulative_required += required
        cumulative_capacity += month_capacity
        cumulative_days += month_days
        cumulative_load = _load(cumulative_required, cumulative_capacity)
        cumulative_slack = cumulative_capacity - cumulative_required
        if cumulative_slack < 0:
            max_shortfall = max(max_shortfall, -cumulative_slack)
            if first_infeasible is None:
                first_infeasible = str(month["month"])
                if cumulative_days:
                    extra_daily = -cumulative_slack / cumulative_days
        if _state(load) == "tight" or _state(cumulative_load) == "tight":
            any_tight = True
        orders = month["_orders"]
        assert isinstance(orders, list)
        rows.append(
            {
                "month": month["month"],
                "month_start": month["month_start"],
                "month_end": month["month_end"],
                "business_days": month_days,
                "orders": orders,
                "order_count": len(orders),
                "booked_pieces": month["_pieces"],
                "booked_minutes": str(v.quantize(booked)),
                "forecast_minutes": str(v.quantize(forecast_minutes)),
                "required_minutes": str(v.quantize(required)),
                "capacity_minutes": str(v.quantize(month_capacity)),
                "slack_minutes": str(v.quantize(month_capacity - required)),
                "load_pct": str(v.quantize(load)) if load is not None else None,
                "cumulative_required_minutes": str(v.quantize(cumulative_required)),
                "cumulative_capacity_minutes": str(v.quantize(cumulative_capacity)),
                "cumulative_slack_minutes": str(v.quantize(cumulative_slack)),
                "cumulative_load_pct": (
                    str(v.quantize(cumulative_load)) if cumulative_load is not None else None
                ),
                "state": _state(load),
                "cumulative_state": _state(cumulative_load),
            }
        )

    total_booked = sum(
        (month["_booked"] for month in months if isinstance(month["_booked"], Decimal)), Decimal(0)
    )
    if first_infeasible is not None:
        verdict = "infeasible_present"
    elif any_tight:
        verdict = "tight_present"
    elif cumulative_required:
        verdict = "feasible_forecast"
    else:
        verdict = "clear"
    return board_payload(
        as_of,
        rows,
        verdict,
        active_lines=line_count,
        daily_capacity_minutes=str(v.quantize(capacity)),
        efficiency_bp=v.parse_int(efficiency_bp, "efficiency_bp"),
        horizon_months=horizon,
        forecast_minutes_per_month=str(v.quantize(forecast_minutes)),
        simulated=bool(forecast_minutes),
        bottleneck_month=_bottleneck(months, loads),
        baseline_bottleneck_month=_bottleneck(
            [{**month, "_required": month["_booked"]} for month in months], baseline_loads
        ),
        first_infeasible_month=first_infeasible,
        max_shortfall_minutes=str(v.quantize(max_shortfall)),
        extra_daily_minutes=str(v.quantize(extra_daily)),
        total_booked_minutes=str(v.quantize(total_booked)),
        total_forecast_minutes=str(v.quantize(forecast_minutes * horizon)),
        total_required_minutes=str(v.quantize(cumulative_required)),
        total_capacity_minutes=str(v.quantize(cumulative_capacity)),
        overdue_orders=overdue,
        beyond_horizon_orders=beyond,
        finished_orders=finished,
    )
