"""Schedule capacity profile by ship week.

Cumulative capacity against the open order book by ship week is a
different question from TNA slippage: whether the factory can sew
what it has promised in the weeks it promised it. The profile
aggregates open work and daily capacity into that answer."""

from __future__ import annotations

from datetime import date, timedelta

from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.domain_dispatch import OPEN_WORK_SQL, daily_capacity, open_work
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session

_WEEK_OF = (
    "date(ship_date, '-' || ((CAST(strftime('%w', ship_date) AS INTEGER) + 6) % 7) || ' days')"
)


def _schedule_capacity_profile_derived(
    session: Session, *, as_of: date, efficiency_bp: int = 8000, horizon_weeks: int = 12
) -> dict[str, object]:
    """Derive the capacity-profile window and overdue orders."""
    weeks = v.int_range(horizon_weeks, "horizon_weeks", 1, 52)
    capacity, line_count = daily_capacity(session, efficiency_bp)
    monday = as_of - timedelta(days=as_of.weekday())
    horizon_end = monday + timedelta(weeks=weeks)
    overdue: list[str] = []
    beyond: list[str] = []
    finished: list[str] = []
    for order in open_work(session):
        if order.remaining_minutes == 0:
            finished.append(order.po)
        elif order.ship_date < as_of:
            overdue.append(order.po)
        elif order.ship_date - timedelta(days=order.ship_date.weekday()) >= horizon_end:
            beyond.append(order.po)
    return {
        "weeks": weeks,
        "capacity": capacity,
        "line_count": line_count,
        "monday": monday.isoformat(),
        "horizon_end": horizon_end.isoformat(),
        "overdue": overdue,
        "beyond": beyond,
        "finished": finished,
    }


schedule_capacity_profile = board_row(
    "schedule_capacity_profile",
    declared_sql(
        "WITH RECURSIVE slots(week_start) AS (",
        " SELECT ? UNION ALL SELECT date(week_start, '+7 days') FROM slots",
        " WHERE week_start < date(?, '-7 days')),",
        " work AS (SELECT * FROM (",
        OPEN_WORK_SQL,
        ")),",
        " grouped AS (",
        "  SELECT MAX(",
        _WEEK_OF,
        ", ?) AS week_start,",
        "   group_concat(po, char(31)) AS orders_text,",
        "   dec_sum(dec_mul(MAX(quantity - produced, 0), smv_minutes))",
        "     AS minutes_text",
        "  FROM (SELECT * FROM work ORDER BY ship_date, po)",
        "  WHERE MAX(quantity - produced, 0) * 1 > 0",
        "   AND dec_mul(MAX(quantity - produced, 0), smv_minutes) COLLATE DEC > '0'",
        "   AND MAX(",
        _WEEK_OF,
        ", ?) < ?",
        "  GROUP BY 1)",
        " SELECT s.week_start, g.orders_text,",
        "  COALESCE(g.minutes_text, '0') AS minutes_text,",
        "  COALESCE((SELECT dec_sum(g2.minutes_text) FROM grouped g2",
        "    WHERE g2.week_start <= s.week_start), '0') AS cumulative_text",
        " FROM slots s LEFT JOIN grouped g ON g.week_start = s.week_start",
        " ORDER BY s.week_start",
    ),
    "week_start; orders=text_list(orders_text);"
    " _required=dec(cumulative_text);"
    " _days=business_days_until(shift_date(week_start, 6));"
    " _capacity=capacity * _days; _slack=_capacity - _required;"
    " _load=_required * 100 / _capacity if _capacity else 0;"
    " remaining_minutes=str(q(dec(minutes_text)));"
    " cumulative_required_minutes=str(q(_required));"
    " cumulative_capacity_minutes=str(q(_capacity));"
    " cumulative_slack_minutes=str(q(_slack));"
    " cumulative_load_pct=str(q(_load)); business_days=_days;"
    " state='infeasible' if _slack < 0"
    "   else 'tight' if _load > 90 else 'feasible'",
    "'infeasible_present' if n_state('infeasible')"
    " else 'tight_present' if n_state('tight')"
    " else 'feasible_profile' if dec(entries[-1]['cumulative_required_minutes'])"
    " else 'clear'",
    "active_lines=line_count; daily_capacity_minutes=str(q(capacity));"
    " horizon_weeks=weeks;"
    " total_remaining_minutes=entries[-1]['cumulative_required_minutes'];"
    " first_infeasible_week=first_where('state', 'infeasible')['week_start']"
    "   if n_state('infeasible') else None;"
    " max_shortfall_minutes=str(q(max("
    "   [-dec(entry['cumulative_slack_minutes']) for entry in entries"
    "     if entry['state'] == 'infeasible'])"
    "   if n_state('infeasible') else dec(0)));"
    " extra_daily_minutes=str(q("
    "   -dec(first_where('state', 'infeasible')['cumulative_slack_minutes'])"
    "   / first_where('state', 'infeasible')['business_days']"
    "   if n_state('infeasible')"
    "     and first_where('state', 'infeasible')['business_days'] else 0));"
    " overdue_orders=overdue; beyond_horizon_orders=beyond;"
    " finished_orders=finished",
    params=("monday", "horizon_end", "monday", "monday", "horizon_end"),
    board_params="efficiency_bp:int=8000; horizon_weeks:int=12",
    derive_fn=_schedule_capacity_profile_derived,
    doc="""Cumulative remaining work by ship week against cumulative capacity.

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
    """,
)
