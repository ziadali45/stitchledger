"""Finite-capacity dispatch: which open order runs next, and can it ship.

Capacity is pooled across active sewing lines at a stated efficiency.
Each open order carries remaining standard minutes (unproduced pieces
times style SMV); the critical ratio compares business days left
before the ship date with the working days that remaining work would
occupy the whole pooled capacity. A ratio below one cannot finish on
time even with every line assigned to it, so it is an expedite case,
not a sequencing problem. The sequence simulation then orders the
same work under one dispatch rule and reports finish dates and
tardiness against ship dates, so rule choice is measured, not argued.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.dates import add_business_days, business_days_between
from stitchledger.errors import refused
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal, row_int

DISPATCH_RULES = ("critical_ratio", "earliest_ship", "shortest_work", "largest_work")


@dataclass(frozen=True)
class OpenWork:
    """One open order's remaining work against its ship date."""

    po: str
    buyer: str
    style: str
    ship_date: date
    quantity: int
    produced: int
    smv_minutes: Decimal

    @property
    def remaining_pieces(self) -> int:
        return max(self.quantity - self.produced, 0)

    @property
    def remaining_minutes(self) -> Decimal:
        return Decimal(self.remaining_pieces) * self.smv_minutes

    def days_left(self, as_of: date) -> int:
        return business_days_between(as_of, self.ship_date)

    def critical_ratio(self, as_of: date, daily_capacity: Decimal) -> Decimal | None:
        """Business days left per working day of remaining work.

        None when no work remains: a finished order has no ratio and
        must not sort as infinitely urgent or infinitely safe.
        """
        if self.remaining_minutes == 0:
            return None
        work_days = self.remaining_minutes / daily_capacity
        return Decimal(self.days_left(as_of)) / work_days


def open_work(session: Session) -> list[OpenWork]:
    """Open orders with produced pieces, in one set-based query.

    Shared by dispatch and the schedule capacity profile so remaining
    work has one definition.
    """
    _open_work_rows = session.fetchall(
        "SELECT po.code AS po, b.code AS buyer, s.code AS style, po.ship_date,"
        " po.quantity, s.smv_minutes,"
        " COALESCE((SELECT SUM(pe.produced) FROM production_entries pe"
        "           WHERE pe.po_id = po.id), 0) AS produced"
        " FROM purchase_orders po"
        " JOIN buyers b ON b.id = po.buyer_id"
        " JOIN styles s ON s.id = po.style_id"
        " WHERE po.status IN ('confirmed', 'in_production')"
        " ORDER BY po.ship_date, po.code"
    )
    return [
        OpenWork(
            po=str(row["po"]),
            buyer=str(row["buyer"]),
            style=str(row["style"]),
            ship_date=v.parse_date(row["ship_date"], "ship_date"),
            quantity=row_int(row, "quantity"),
            produced=row_int(row, "produced"),
            smv_minutes=row_decimal(row, "smv_minutes"),
        )
        for row in _open_work_rows
    ]


def daily_capacity(session: Session, efficiency_bp: int) -> tuple[Decimal, int]:
    """Pooled standard minutes per working day across active lines.

    Shared capacity definition for dispatch and schedule profiling;
    zero efficiency and no active line refuse rather than plan on air.
    """
    efficiency = Decimal(v.bp_range(efficiency_bp, "efficiency_bp")) / Decimal(10000)
    if efficiency == 0:
        raise refused("zero_efficiency", "efficiency_bp must be above zero to plan capacity")
    lines = session.fetchall(
        "SELECT operators, shift_minutes FROM sewing_lines WHERE status = 'active'"
    )
    if not lines:
        raise refused("no_active_lines", "no active sewing line: dispatch has no capacity")
    staffed = sum(row_int(r, "operators") * row_int(r, "shift_minutes") for r in lines)
    return Decimal(staffed) * efficiency, len(lines)


def ratio_text(ratio: Decimal | None) -> str | None:
    return None if ratio is None else str(v.quantize(ratio, "0.001"))


def dispatch_board(session: Session, *, as_of: date, efficiency_bp: int = 8000) -> BoardResult:
    """Open orders ranked by critical ratio, most urgent first.

    Orders with no remaining work are reported separately as finished
    rather than ranked: they need shipment, not sewing capacity.
    """
    capacity_per_day, line_count = daily_capacity(session, efficiency_bp)
    work = open_work(session)
    ranked: list[tuple[Decimal, OpenWork]] = []
    finished: list[str] = []
    for order in work:
        ratio = order.critical_ratio(as_of, capacity_per_day)
        if ratio is None:
            finished.append(order.po)
        else:
            ranked.append((ratio, order))
    ranked.sort(key=lambda pair: (pair[0], pair[1].ship_date, pair[1].po))
    dispatch_board_rows: list[Payload] = []
    expedite: list[str] = []
    for ratio, order in ranked:
        dispatch_board_state = (
            "expedite" if ratio < 1 else "tight" if ratio < Decimal("1.5") else "feasible"
        )
        if dispatch_board_state == "expedite":
            expedite.append(order.po)
        dispatch_board_rows.append(
            {
                "po": order.po,
                "buyer": order.buyer,
                "style": order.style,
                "ship_date": order.ship_date.isoformat(),
                "remaining_pieces": order.remaining_pieces,
                "remaining_minutes": str(v.quantize(order.remaining_minutes, "0.01")),
                "business_days_left": order.days_left(as_of),
                "critical_ratio": ratio_text(ratio),
                "state": dispatch_board_state,
            }
        )
    total_minutes = sum((order.remaining_minutes for _, order in ranked), Decimal(0))
    dispatch_board_verdict = (
        "expedite"
        if expedite
        else "tight"
        if dispatch_board_rows and dispatch_board_rows[0]["state"] == "tight"
        else "feasible"
    )
    return (
        as_of,
        dispatch_board_rows,
        dispatch_board_verdict if dispatch_board_rows else "clear",
        {
            "active_lines": line_count,
            "daily_capacity_minutes": str(v.quantize(capacity_per_day, "0.01")),
            "open_orders": len(work),
            "finished_orders": finished,
            "expedite_orders": expedite,
            "total_remaining_minutes": str(v.quantize(total_minutes, "0.01")),
        },
    )


def _rule_key(
    rule: str, as_of: date, daily_capacity: Decimal
) -> Callable[[OpenWork], tuple[object, ...]]:
    """Sort key per dispatch rule; ties always break by ship date, code."""
    if rule == "earliest_ship":
        return lambda order: (order.ship_date, order.po)
    if rule == "shortest_work":
        return lambda order: (order.remaining_minutes, order.ship_date, order.po)
    if rule == "largest_work":
        return lambda order: (-order.remaining_minutes, order.ship_date, order.po)
    return lambda order: (
        order.critical_ratio(as_of, daily_capacity) or Decimal(0),
        order.ship_date,
        order.po,
    )


def dispatch_sequence(
    session: Session, *, as_of: date, rule: str = "critical_ratio", efficiency_bp: int = 8000
) -> BoardResult:
    """Simulate pooled capacity running open work in dispatch order.

    Each order occupies the pooled capacity for its remaining minutes;
    its finish date is the business day the cumulative work completes.
    Tardiness is business days the finish lands after the ship date.
    Finished orders are excluded: they consume no sewing capacity.
    """
    chosen = v.require_choice(rule, "rule", DISPATCH_RULES)
    capacity_per_day, line_count = daily_capacity(session, efficiency_bp)
    pending = [order for order in open_work(session) if order.remaining_minutes > 0]
    pending.sort(key=_rule_key(chosen, as_of, capacity_per_day))
    dispatch_sequence_rows: list[Payload] = []
    cumulative = Decimal(0)
    late: list[str] = []
    total_tardiness = 0
    worst_tardiness = 0
    for position, order in enumerate(pending, start=1):
        cumulative += order.remaining_minutes
        finish_offset = int((cumulative / capacity_per_day).to_integral_value(ROUND_CEILING))
        finish = add_business_days(as_of, finish_offset)
        tardiness = max(business_days_between(order.ship_date, finish), 0)
        if tardiness:
            late.append(order.po)
            total_tardiness += tardiness
            worst_tardiness = max(worst_tardiness, tardiness)
        dispatch_sequence_rows.append(
            {
                "position": position,
                "po": order.po,
                "buyer": order.buyer,
                "ship_date": order.ship_date.isoformat(),
                "remaining_minutes": str(v.quantize(order.remaining_minutes, "0.01")),
                "cumulative_minutes": str(v.quantize(cumulative, "0.01")),
                "finish_date": finish.isoformat(),
                "tardiness_business_days": tardiness,
                "state": "late" if tardiness else "on_time",
            }
        )
    return (
        as_of,
        dispatch_sequence_rows,
        ("late" if late else "on_time" if dispatch_sequence_rows else "clear"),
        {
            "rule": chosen,
            "active_lines": line_count,
            "daily_capacity_minutes": str(v.quantize(capacity_per_day, "0.01")),
            "sequenced_orders": len(dispatch_sequence_rows),
            "late_orders": late,
            "total_tardiness_business_days": total_tardiness,
            "worst_tardiness_business_days": worst_tardiness,
        },
    )
