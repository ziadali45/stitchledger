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

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.dates import business_days_between
from stitchledger.errors import refuse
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


# Open purchase orders: confirmed or in production, the one status
# filter shared by dispatch, boards and schedule queries.
OPEN_PO_WHERE = " WHERE po.status IN ('confirmed', 'in_production')"
ORDER_FROM = " FROM purchase_orders po"
ORDER_BY_SHIP_DATE = " ORDER BY po.ship_date, po.code"
CAPA_FINDING_FROM = " FROM capa_actions c JOIN audit_findings f ON f.id = c.finding_id"
DEBIT_ORDER_JOIN = " JOIN purchase_orders po ON po.id = dn.po_id"
HELD_RESERVATION_WHERE = " WHERE r.status = 'held'"
OPEN_PO_LINES_WHERE = " WHERE po_id = ? AND status != 'cancelled'"

ORDER_VALUE_SUBQUERY = " COALESCE((SELECT SUM(quantity * unit_price_cents) FROM purchase_orders"
ACCEPTED_CASE = " SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted,"
REJECTED_CASE = " SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected,"
INSPECTION_COUNT_SUBQUERY = " (SELECT COUNT(*) FROM inspections i WHERE i.po_id = po.id"
OUTSTANDING_SUBQUERY = " COALESCE((SELECT SUM(amount_cents - paid_cents) FROM invoices"
PENALTY_SUBQUERY = " COALESCE((SELECT SUM(pa.amount_cents) FROM penalty_accruals pa"
CAPA_OPEN_WHERE = " WHERE c.status NOT IN ('done', 'verified')"
ACTIVE_LINES_SELECT = "SELECT operators, shift_minutes FROM sewing_lines WHERE status = 'active'"
RESERVATION_ORDER_JOIN = " JOIN purchase_orders po ON po.id = r.po_id"
ORDER_BUYER_JOIN = " JOIN buyers b ON b.id = po.buyer_id"
CARTON_QTY_SELECT = "SELECT COALESCE(SUM(quantity), 0) AS n FROM cartons"
SUBCONTRACT_FROM = " FROM subcontract_orders WHERE status != 'cancelled'"
ORDER_BUYER_FROM_SQL = " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id"
MAINTENANCE_MACHINE_FROM = " FROM maintenance_jobs j JOIN machines m ON m.id = j.machine_id"
WASH_RECIPE_FROM = " FROM wash_batches b JOIN wash_recipes r ON r.id = b.recipe_id"

# Open orders with produced pieces: the one remaining-work definition
# shared by dispatch, sequencing and the schedule capacity profile.
OPEN_WORK_SQL = (
    "SELECT po.code AS po, b.code AS buyer, s.code AS style, po.ship_date,"  # noqa: S608
    " po.quantity, s.smv_minutes,"
    " COALESCE((SELECT SUM(pe.produced) FROM production_entries pe"
    "           WHERE pe.po_id = po.id), 0) AS produced" + ORDER_FROM +
    " JOIN buyers b ON b.id = po.buyer_id"
    " JOIN styles s ON s.id = po.style_id" + OPEN_PO_WHERE
)


def open_work(session: Session) -> list[OpenWork]:
    """Open orders with produced pieces, in one set-based query."""
    _open_work_rows = session.fetchall(OPEN_WORK_SQL + ORDER_BY_SHIP_DATE)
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
        refuse("zero_efficiency", "efficiency_bp must be above zero to plan capacity")
    lines = session.fetchall(
        "SELECT operators, shift_minutes FROM sewing_lines WHERE status = 'active'"
    )
    if not lines:
        refuse("no_active_lines", "no active sewing line: dispatch has no capacity")
    staffed = sum(row_int(r, "operators") * row_int(r, "shift_minutes") for r in lines)
    return Decimal(staffed) * efficiency, len(lines)


def _dispatch_board_derived(
    session: Session, *, as_of: date, efficiency_bp: int = 8000
) -> dict[str, object]:
    """Derive the board values a stated row cannot."""
    capacity, line_count = daily_capacity(session, efficiency_bp)
    work = open_work(session)
    return {
        "capacity": capacity,
        "line_count": line_count,
        "open_orders": len(work),
        "finished": [order.po for order in work if order.remaining_minutes == 0],
    }


dispatch_board = board_row(
    "dispatch_board",
    f"SELECT * FROM ({OPEN_WORK_SQL}) ORDER BY ship_date, po",  # noqa: S608
    "po; buyer; style; ship_date;"
    " remaining_pieces=max(quantity - produced, 0);"
    " _minutes=remaining_pieces * dec(smv_minutes);"
    " remaining_minutes=str(q(_minutes));"
    " business_days_left=business_days_to(ship_date);"
    " _ratio=business_days_left / (_minutes / capacity) if _minutes else 999;"
    " critical_ratio=str(q(_ratio, '0.001'));"
    " state='finished' if not _minutes"
    "   else 'expedite' if _ratio < 1"
    "   else 'tight' if _ratio < 1.5 else 'feasible'",
    "'expedite' if n_state('expedite')"
    " else 'tight' if n_state('tight')"
    " else 'feasible' if len(entries) > len(finished) else 'clear'",
    "active_lines=line_count;"
    " daily_capacity_minutes=str(q(capacity));"
    " open_orders=open_orders; finished_orders=finished;"
    " expedite_orders=[entry['po'] for entry in entries"
    "   if entry['state'] == 'expedite'];"
    " total_remaining_minutes=str(q(dec(total('remaining_minutes'))))",
    keep="state != 'finished'",
    sort_by="(_ratio, ship_date, po)",
    board_params="efficiency_bp:int=8000",
    derive_fn=_dispatch_board_derived,
    doc="""Open orders ranked by critical ratio, most urgent first.

    Orders with no remaining work are reported separately as finished
    rather than ranked: they need shipment, not sewing capacity.
    """,
)


def _dispatch_sequence_derived(
    session: Session, *, as_of: date, rule: str = "critical_ratio", efficiency_bp: int = 8000
) -> dict[str, object]:
    """Derive the board values a stated row cannot."""
    chosen = v.require_choice(rule, "rule", DISPATCH_RULES)
    capacity, line_count = daily_capacity(session, efficiency_bp)
    return {"rule": chosen, "capacity": capacity, "line_count": line_count}


dispatch_sequence = board_row(
    "dispatch_sequence",
    f"SELECT * FROM ({OPEN_WORK_SQL}) ORDER BY ship_date, po",  # noqa: S608
    "position=int(len([item for item in prior if item['_minutes'] > 0]) + 1);"
    " po; buyer; ship_date;"
    " _minutes=max(quantity - produced, 0) * dec(smv_minutes);"
    " remaining_minutes=str(q(_minutes));"
    " _cumulative=sum([item['_minutes'] for item in prior]) + _minutes;"
    " cumulative_minutes=str(q(_cumulative));"
    " finish_date=business_date_plus(ceil(_cumulative / capacity));"
    " tardiness_business_days=int(max("
    "   business_days_between(ship_date, finish_date), 0));"
    " _ratio=business_days_to(ship_date) / (_minutes / capacity)"
    "   if _minutes else 0;"
    " state='excluded' if not _minutes"
    "   else 'late' if tardiness_business_days else 'on_time'",
    "'late' if n_state('late')"
    " else 'on_time' if len(entries) > n_state('excluded') else 'clear'",
    "rule=rule; active_lines=line_count;"
    " daily_capacity_minutes=str(q(capacity));"
    " sequenced_orders=len(entries) - n_state('excluded');"
    " late_orders=names_where('state', 'late', 'po');"
    " total_tardiness_business_days=total('tardiness_business_days');"
    " worst_tardiness_business_days=max(vals('tardiness_business_days'))"
    "   if entries else 0",
    keep="state != 'excluded'",
    sort_by="(ship_date, po) if rule == 'earliest_ship'"
    " else (_minutes, ship_date, po) if rule == 'shortest_work'"
    " else (-_minutes, ship_date, po) if rule == 'largest_work'"
    " else (_ratio, ship_date, po)",
    board_params="rule:str=critical_ratio; efficiency_bp:int=8000",
    derive_fn=_dispatch_sequence_derived,
    doc="""Simulate pooled capacity running open work in dispatch order.

    Each order occupies the pooled capacity for its remaining minutes;
    its finish date is the business day the cumulative work completes.
    Tardiness is business days the finish lands after the ship date.
    Finished orders are excluded: they consume no sewing capacity.
    """,
)
