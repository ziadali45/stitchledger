"""Expedite planning for open orders behind the dispatch board.

The dispatch board names which orders are tight; the expedite plan
prices the overtime and sequencing needed to recover them. It
reads the same open-work and daily-capacity homes the board uses."""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.domain_dispatch import OPEN_WORK_SQL, daily_capacity
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session


def _expedite_plan_derived(
    session: Session, *, as_of: date, efficiency_bp: int = 8000, overtime_bp: int = 0
) -> dict[str, object]:
    """Derive expedite capacity, line count and overtime share."""
    capacity, line_count = daily_capacity(session, efficiency_bp)
    return {
        "capacity": capacity,
        "line_count": line_count,
        "overtime": v.bp_range(overtime_bp, "overtime_bp"),
    }


expedite_plan = board_row(
    "expedite_plan",
    declared_sql("SELECT * FROM (", OPEN_WORK_SQL, ") ORDER BY ship_date, po"),
    "po; buyer; ship_date;"
    " _minutes=max(quantity - produced, 0) * dec(smv_minutes);"
    " remaining_minutes=str(q(_minutes));"
    " business_days_left=business_days_to(ship_date);"
    " _ratio=business_days_left / (_minutes / capacity) if _minutes else 999;"
    " critical_ratio=str(q(_ratio, '0.001'));"
    " _window=capacity * business_days_left;"
    " _shortfall=_minutes if business_days_left <= 0 else _minutes - _window;"
    " shortfall_minutes=str(q(_shortfall));"
    " _uplift=_shortfall * 10000 / _window if business_days_left > 0 else None;"
    " required_uplift_bp=ceil(_uplift) if _uplift is not None else None;"
    " state='excluded' if not _minutes or _ratio >= 1"
    "   else 'overdue' if business_days_left <= 0"
    "   else 'recoverable' if overtime >= _uplift else 'short'",
    "'overdue_present' if n_state('overdue')"
    " else 'no_expedite' if not n_state('recoverable') + n_state('short')"
    " else 'covered_by_overtime' if not n_state('short')"
    " else 'overtime_short'",
    "active_lines=line_count; daily_capacity_minutes=str(q(capacity));"
    " overtime_bp=overtime;"
    " expedite_orders=len(entries) - n_state('excluded');"
    " overdue_orders=names_where('state', 'overdue', 'po');"
    " worst_required_uplift_bp=ceil(max("
    "   [item['_uplift'] for entry, item in zip(entries, intermediates)"
    "     if entry['state'] in ('recoverable', 'short')]))"
    "   if n_state('recoverable') + n_state('short') else None",
    keep="state != 'excluded'",
    board_params="efficiency_bp:int=8000; overtime_bp:int=0",
    derive_fn=_expedite_plan_derived,
    doc="""Capacity uplift each expedite order needs to still ship on time.

    For an order whose critical ratio is below one, the shortfall is
    the remaining minutes the pooled capacity cannot cover before the
    ship date. The required uplift is that shortfall as a share of
    the capacity available in the window; the stated overtime is
    judged against the worst order, since overtime is factory-wide.
    An order already past its ship date has no window: it is reported
    as overdue with no uplift figure rather than a fictional one.
    """,
)
