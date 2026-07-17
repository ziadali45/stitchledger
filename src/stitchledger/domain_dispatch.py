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
The sequence also answers what-if capacity questions -- extra
operators, overtime, a line taken out -- against the same baseline
in the same answer, without writing anything: a simulation is a
question about the plan, never a change to it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.boards import board_row
from stitchledger.dates import business_days_between
from stitchledger.errors import refuse
from stitchledger.report_types import OPEN_PO_WHERE, ORDER_BY_SHIP_DATE, ORDER_FROM
from stitchledger.sql_fragments import declared_sql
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


# Open orders with produced pieces: the one remaining-work definition
# shared by dispatch, sequencing and the schedule capacity profile.
OPEN_WORK_SQL = (
    declared_sql("SELECT po.code AS po, b.code AS buyer, s.code AS style, po.ship_date,"
    " po.quantity, s.smv_minutes,"
    " COALESCE((SELECT SUM(pe.produced) FROM production_entries pe"
    "           WHERE pe.po_id = po.id), 0) AS produced", ORDER_FROM,
    " JOIN buyers b ON b.id = po.buyer_id"
    " JOIN styles s ON s.id = po.style_id", OPEN_PO_WHERE)
)


def open_work(session: Session) -> list[OpenWork]:
    """Open orders with produced pieces, in one set-based query."""
    _open_work_rows = session.fetchall(OPEN_WORK_SQL + ORDER_BY_SHIP_DATE)
    return [ OpenWork( po=str(row["po"]),
            buyer=str(row["buyer"]),
            style=str(row["style"]),
            ship_date=v.parse_date(row["ship_date"], "ship_date"),
            quantity=row_int(row, "quantity"),
            produced=row_int(row, "produced"),
            smv_minutes=row_decimal(row, "smv_minutes"),
        )
        for row in _open_work_rows
    ]


# Active lines with their codes: capacity pooling needs operators and
# shift, and a what-if exclusion names its line by code, so the code
# travels with the row instead of a second lookup per simulation.
ACTIVE_LINES_SQL = declared_sql(
    "SELECT code, operators, shift_minutes FROM sewing_lines"
    " WHERE status = 'active' ORDER BY code"
)


def daily_capacity(
    session: Session,
    efficiency_bp: int,
    *,
    extra_operators: int = 0,
    overtime_minutes: int = 0,
    exclude_line: str = "",
) -> tuple[Decimal, int]:
    """Pooled standard minutes per working day across active lines.

    Shared capacity definition for dispatch and schedule profiling;
    zero efficiency and no active line refuse rather than plan on air.
    The keyword arguments state a what-if floor instead of the real
    one, through this same definition so a simulation can never drift
    from the baseline it is compared with: ``exclude_line`` drops one
    active line by code, ``overtime_minutes`` lengthens every
    operator's day (extra operators included) by that many minutes,
    and ``extra_operators`` adds operators working the included
    floor's average shift -- they join the pooled floor, so no single
    line's shift is theirs to claim. Nothing here writes: the floor
    is read, the answer is arithmetic.
    """
    efficiency = v.bp_fraction(efficiency_bp, "efficiency_bp")
    if efficiency == 0:
        refuse("zero_efficiency", "efficiency_bp must be above zero to plan capacity")
    lines = session.fetchall(ACTIVE_LINES_SQL)
    if not lines:
        refuse("no_active_lines", "no active sewing line: dispatch has no capacity")
    included = [line for line in lines if str(line["code"]) != exclude_line]
    if exclude_line and len(included) == len(lines):
        refuse(
            "exclude_line_not_active",
            f"exclude_line {exclude_line!r} is not an active sewing line",
            field="exclude_line",
        )
    if not included:
        # Extra operators join a line's shift; with every line
        # excluded there is no shift for them to join, so they cannot
        # substitute for the floor they were added to.
        refuse(
            "no_active_lines",
            f"excluding {exclude_line!r} leaves no active sewing line:"
            " dispatch has no capacity",
        )
    operators = sum(row_int(line, "operators") for line in included)
    staffed = sum(
        row_int(line, "operators") * row_int(line, "shift_minutes") for line in included
    )
    # One division, of an exact integer numerator: the per-operator
    # day (average shift plus overtime) times the whole headcount.
    # Stated this way the no-simulation case divides back to exactly
    # the staffed minutes, so a plain answer never moves by a
    # rounding epsilon against the baseline it reports beside it.
    staffed_minutes = Decimal(
        (staffed + overtime_minutes * operators) * (operators + extra_operators)
    ) / Decimal(operators)
    return staffed_minutes * efficiency, len(included)


def _dispatch_board_derived(
    session: Session, *, as_of: date, efficiency_bp: int = 8000
) -> dict[str, object]:
    """Derive dispatch capacity and the finished-order list."""
    capacity, line_count = daily_capacity(session, efficiency_bp)
    work = open_work(session)
    return {"capacity": capacity, "line_count": line_count,
        "open_orders": len(work),
        "finished": [order.po for order in work if order.remaining_minutes == 0],
    }


dispatch_board = board_row(
    "dispatch_board",
    declared_sql('SELECT * FROM (', OPEN_WORK_SQL, ') ORDER BY ship_date, po'),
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
    session: Session,
    *,
    as_of: date,
    rule: str = "critical_ratio",
    efficiency_bp: int = 8000,
    extra_operators: int = 0,
    overtime_minutes: int = 0,
    exclude_line: str = "-",
) -> dict[str, object]:
    """Derive baseline and simulated capacity for the sequence.

    Both capacities come from the one capacity definition, at the
    same stated efficiency: efficiency is the plan's assumption, the
    simulation arguments are the change being questioned, so the
    baseline differs from the simulation by exactly that change and
    nothing else. ``exclude_line`` defaults to ``"-"`` -- a value no
    line code can take, since codes start alphanumeric -- because an
    optional text board parameter still needs a stated default; it
    is normalised to the empty string the payload reports.
    """
    chosen = v.require_choice(rule, "rule", DISPATCH_RULES)
    excluded = "" if exclude_line == "-" else exclude_line
    baseline_capacity, line_count = daily_capacity(session, efficiency_bp)
    capacity, simulated_line_count = daily_capacity(
        session,
        efficiency_bp,
        extra_operators=extra_operators,
        overtime_minutes=overtime_minutes,
        exclude_line=excluded,
    )
    return {
        "rule": chosen,
        "capacity": capacity,
        "baseline_capacity": baseline_capacity,
        "line_count": line_count,
        "simulated_line_count": simulated_line_count,
        "exclude_line": excluded,
        "simulated": bool(extra_operators or overtime_minutes or excluded),
    }


# One sequence, two capacities: the headline fields answer the
# simulated floor, the baseline_* fields the real one, from the same
# cumulative work. That sharing is sound because capacity cannot
# reorder the sequence -- every rule either ignores capacity or, for
# critical ratio, scales every order's ratio by the same capacity --
# so baseline and simulation differ only in when each order finishes,
# never in the order it runs. With no simulation argument the two
# capacities are equal and the answer is the plain sequence.
dispatch_sequence = board_row(
    "dispatch_sequence",
    declared_sql('SELECT * FROM (', OPEN_WORK_SQL, ') ORDER BY ship_date, po'),
    "position=int(len([item for item in prior if item['_minutes'] > 0]) + 1);"
    " po; buyer; ship_date;"
    " _minutes=max(quantity - produced, 0) * dec(smv_minutes);"
    " remaining_minutes=str(q(_minutes));"
    " _cumulative=sum([item['_minutes'] for item in prior]) + _minutes;"
    " cumulative_minutes=str(q(_cumulative));"
    " baseline_finish_date=business_date_plus(ceil(_cumulative / baseline_capacity));"
    " baseline_tardiness_business_days=int(max("
    "   business_days_between(ship_date, baseline_finish_date), 0));"
    " baseline_state='excluded' if not _minutes"
    "   else 'late' if baseline_tardiness_business_days else 'on_time';"
    " finish_date=business_date_plus(ceil(_cumulative / capacity));"
    " simulated_finish_date=finish_date;"
    " tardiness_business_days=int(max("
    "   business_days_between(ship_date, finish_date), 0));"
    " simulated_tardiness_business_days=tardiness_business_days;"
    " _ratio=business_days_to(ship_date) / (_minutes / capacity)"
    "   if _minutes else 0;"
    " state='excluded' if not _minutes"
    "   else 'late' if tardiness_business_days else 'on_time';"
    " simulated_state=state;"
    " state_change='late_to_on_time'"
    "   if baseline_state == 'late' and state == 'on_time'"
    "   else 'on_time_to_late'"
    "   if baseline_state == 'on_time' and state == 'late'"
    "   else 'unchanged';"
    " simulated=simulated",
    "'late' if n_state('late')"
    " else 'on_time' if len(entries) > n_state('excluded') else 'clear'",
    "rule=rule; active_lines=line_count;"
    " simulated_active_lines=simulated_line_count;"
    " daily_capacity_minutes=str(q(capacity));"
    " baseline_daily_capacity_minutes=str(q(baseline_capacity));"
    " simulated_daily_capacity_minutes=str(q(capacity));"
    " efficiency_bp=efficiency_bp;"
    " simulated=simulated; extra_operators=extra_operators;"
    " overtime_minutes=overtime_minutes; exclude_line=exclude_line;"
    " sequenced_orders=len(entries) - n_state('excluded');"
    " baseline_verdict='late' if n_where('baseline_state', 'late')"
    "   else 'on_time' if len(entries) > n_state('excluded') else 'clear';"
    " simulated_verdict='late' if n_state('late')"
    "   else 'on_time' if len(entries) > n_state('excluded') else 'clear';"
    # The sequenced set is the same on both floors, so the verdict
    # changes exactly when lateness itself appears or disappears.
    " verdict_changed=(n_where('baseline_state', 'late') > 0)"
    "   != (n_state('late') > 0);"
    " late_orders=names_where('state', 'late', 'po');"
    " baseline_late_orders=names_where('baseline_state', 'late', 'po');"
    " simulated_late_orders=names_where('state', 'late', 'po');"
    " rescued_orders=names_where('state_change', 'late_to_on_time', 'po');"
    " newly_late_orders=names_where('state_change', 'on_time_to_late', 'po');"
    " total_tardiness_business_days=total('tardiness_business_days');"
    " baseline_total_tardiness_business_days="
    "   total('baseline_tardiness_business_days');"
    " simulated_total_tardiness_business_days=total('tardiness_business_days');"
    " worst_tardiness_business_days=max(vals('tardiness_business_days'))"
    "   if entries else 0",
    keep="state != 'excluded'",
    sort_by="(ship_date, po) if rule == 'earliest_ship'"
    " else (_minutes, ship_date, po) if rule == 'shortest_work'"
    " else (-_minutes, ship_date, po) if rule == 'largest_work'"
    " else (_ratio, ship_date, po)",
    # Bounds are stated where the parameter is declared: overtime
    # beyond one extra shift a day is a second shift, not overtime,
    # and a thousand extra operators is a new floor, not a tweak to
    # this one -- both belong in the data, not in a what-if.
    board_params="rule:str=critical_ratio; efficiency_bp:int=8000;"
    " extra_operators:int=0:0..1000; overtime_minutes:int=0:0..480;"
    " exclude_line:str=-",
    derive_fn=_dispatch_sequence_derived,
    doc="""Simulate pooled capacity running open work in dispatch order.

    Each order occupies the pooled capacity for its remaining minutes;
    its finish date is the business day the cumulative work completes.
    Tardiness is business days the finish lands after the ship date.
    Finished orders are excluded: they consume no sewing capacity.

    What-if arguments recompute the same sequence on a questioned
    floor without writing anything: --extra-operators adds operators
    at the floor's average shift, --overtime-minutes lengthens every
    operator's day, and --exclude-line drops one active line by code
    (the default "-" excludes nothing). Headline fields and the
    verdict answer the simulated floor and are flagged simulated;
    baseline_* fields, rescued_orders and newly_late_orders state
    the real floor beside it and what the change would move.
    """,
)
