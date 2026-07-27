"""TNA generation, status, late risk and order closing split from order rules."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from stitchledger import report_types as rt
from stitchledger import validate as v
from stitchledger.dates import add_business_days, business_days_between, parse_weekend
from stitchledger.errors import bad_transition, fail, refuse
from stitchledger.records import create_record, fetch_record
from stitchledger.render import BoardResult, Payload, dated_payload
from stitchledger.report_types import OPEN_PO_WHERE
from stitchledger.specs import entity
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session, row_int

# Default time-and-action milestones as business days before ship date.
TNA_TEMPLATE: tuple[tuple[str, int], ...] = (
    ("order_confirmation", 90),
    ("fabric_booking", 80),
    ("lab_dip_approval", 70),
    ("fabric_inhouse", 45),
    ("trim_inhouse", 40),
    ("pp_sample_approval", 35),
    ("cutting_start", 30),
    ("sewing_start", 25),
    ("inline_inspection", 15),
    ("finishing_complete", 7),
    ("final_audit", 3),
    ("shipment", 0),
)


@dataclass(frozen=True)
class MilestoneNode:
    """One CPM activity in integer day offsets from a stated anchor.

    ``duration_days`` is the lead time the activity needs after its
    predecessors finish. ``release_finish_day`` floors the earliest
    finish (a planned date the plan does not pull earlier, or today for
    work still open); ``fixed_finish_day`` pins it (a recorded actual).
    The two floors are alternatives, never both.
    """

    name: str
    duration_days: int
    predecessors: tuple[str, ...] = ()
    release_finish_day: int | None = None
    fixed_finish_day: int | None = None


@dataclass(frozen=True)
class MilestoneSchedule:
    """Forward/backward-pass result for one milestone, in day offsets."""

    name: str
    duration_days: int
    earliest_start_day: int
    earliest_finish_day: int
    latest_start_day: int
    latest_finish_day: int
    total_float_days: int
    critical: bool


def critical_path(
    nodes: tuple[MilestoneNode, ...], *, deadline_day: int
) -> tuple[MilestoneSchedule, ...]:
    """Critical-path method over a milestone network.

    Forward pass in topological order: earliest finish is the later of
    (latest predecessor finish + duration) and any release floor, or
    the fixed actual; earliest start is finish minus duration, so a
    floored finish shifts the start with it. Backward pass in reverse
    topological order from ``deadline_day``: latest finish is the
    earliest latest-start among successors (the deadline for terminal
    milestones), latest start is that minus duration. Total float is
    latest start minus earliest start — how far the milestone can slip
    before the deadline breaks; it is negative when the projected
    finish already passes the deadline. Critical milestones are those
    at the minimum float: the driving path, which is float zero only
    when the deadline equals the projected finish. Results come back
    in input order. A duplicate name, unknown predecessor, negative
    duration, conflicting finish floors or a dependency cycle is a
    typed refusal, never a silently repaired network.
    """
    by_name: dict[str, MilestoneNode] = {}
    for node in nodes:
        if node.name in by_name:
            refuse("cpm_duplicate_milestone", f"milestone {node.name!r} is declared twice",
                milestone=node.name)
        if node.duration_days < 0:
            fail("out_of_range", f"milestone {node.name!r} has a negative duration",
                milestone=node.name, duration_days=node.duration_days)
        if node.release_finish_day is not None and node.fixed_finish_day is not None:
            refuse("cpm_conflicting_finish",
                f"milestone {node.name!r} states both a release and a fixed finish",
                milestone=node.name)
        by_name[node.name] = node
    successors: dict[str, list[str]] = {name: [] for name in by_name}
    indegree: dict[str, int] = {}
    for node in nodes:
        for predecessor in node.predecessors:
            if predecessor not in by_name:
                refuse("cpm_unknown_predecessor",
                    f"milestone {node.name!r} depends on unknown {predecessor!r}",
                    milestone=node.name, predecessor=predecessor)
            successors[predecessor].append(node.name)
        indegree[node.name] = len(node.predecessors)
    # Kahn topological order, input order among ready nodes so the
    # traversal — and any cycle refusal — is deterministic.
    ready = [node.name for node in nodes if indegree[node.name] == 0]
    order: list[str] = []
    while ready:
        name = ready.pop(0)
        order.append(name)
        for successor in successors[name]:
            indegree[successor] -= 1
            if indegree[successor] == 0:
                ready.append(successor)
    if len(order) != len(nodes):
        cyclic = sorted(name for name, degree in indegree.items() if degree > 0)
        refuse("cpm_cycle", f"milestone dependencies cycle through {cyclic}", milestones=cyclic)
    earliest_finish: dict[str, int] = {}
    for name in order:
        node = by_name[name]
        if node.fixed_finish_day is not None:
            earliest_finish[name] = node.fixed_finish_day
            continue
        start = max((earliest_finish[p] for p in node.predecessors), default=0)
        finish = start + node.duration_days
        if node.release_finish_day is not None:
            finish = max(finish, node.release_finish_day)
        earliest_finish[name] = finish
    latest_start: dict[str, int] = {}
    latest_finish: dict[str, int] = {}
    for name in reversed(order):
        node = by_name[name]
        latest_finish[name] = min(
            (latest_start[s] for s in successors[name]), default=deadline_day
        )
        latest_start[name] = latest_finish[name] - node.duration_days
    floats = {
        name: latest_start[name] - (earliest_finish[name] - by_name[name].duration_days)
        for name in order
    }
    minimum_float = min(floats.values(), default=0)
    return tuple(
        MilestoneSchedule(
            name=node.name,
            duration_days=node.duration_days,
            earliest_start_day=earliest_finish[node.name] - node.duration_days,
            earliest_finish_day=earliest_finish[node.name],
            latest_start_day=latest_start[node.name],
            latest_finish_day=latest_finish[node.name],
            total_float_days=floats[node.name],
            critical=floats[node.name] == minimum_float,
        )
        for node in nodes
    )


def _tna_nodes(
    milestones: list[tuple[str, str, date, date | None]],
    *,
    anchor: date,
    as_of: date,
    delay_finish_day: dict[str, int] | None = None,
) -> tuple[MilestoneNode, ...]:
    """Map stored TNA rows onto the CPM network.

    The data model stores no dependency or duration columns — only a
    planned date, an optional done date and a status per milestone —
    so the declared sequence (planned-date order) is the dependency
    chain: each milestone depends on its predecessor, and the planned
    gap between consecutive milestones is the minimum lead time to
    reach it. A done milestone finishes on its done date, or on its
    planned date when no done date was recorded; a waived milestone
    needs no lead time and passes the chain through; an open milestone
    finishes no earlier than planned and no earlier than ``as_of``
    (open work cannot complete in the past, and the plan is not pulled
    earlier than its planned dates). ``delay_finish_day`` raises one
    open milestone's finish floor for the delay simulation.
    """
    nodes: list[MilestoneNode] = []
    previous_planned: date | None = None
    previous_name: str | None = None
    for name, status, planned, done in milestones:
        gap = (planned - previous_planned).days if previous_planned is not None else 0
        predecessors = (previous_name,) if previous_name is not None else ()
        if status == "done":
            node = MilestoneNode(name, gap, predecessors,
                fixed_finish_day=((done or planned) - anchor).days)
        elif status == "waived":
            node = MilestoneNode(name, 0, predecessors)
        else:
            floor = max((planned - anchor).days, (as_of - anchor).days)
            if delay_finish_day and name in delay_finish_day:
                floor = max(floor, delay_finish_day[name])
            node = MilestoneNode(name, gap, predecessors, release_finish_day=floor)
        nodes.append(node)
        previous_planned, previous_name = planned, name
    return tuple(nodes)


def _critical_path_payload(
    rows: list[dict[str, object]],
    *,
    ship: date,
    as_of: date,
    delay_milestone: str,
    delay_days: int,
) -> Payload | None:
    """CPM board for one PO's TNA rows, plus an optional delay simulation.

    The simulation re-runs the passes with the named open milestone's
    finish floored ``delay_days`` past its baseline projected finish
    and names every milestone whose projected finish moves; nothing
    is written. Float is measured against the ship date, so buffer
    days are the uniform float of the chain when the plan holds.
    """
    milestones = [
        (
            str(row["name"]),
            str(row["status"]),
            v.parse_date(row["planned_date"], "planned_date"),
            v.parse_date(row["done_date"], "done_date") if row["done_date"] else None,
        )
        for row in rows
    ]
    if delay_milestone:
        known = {name: status for name, status, _, _ in milestones}
        if delay_milestone not in known:
            refuse("unknown_milestone",
                f"no TNA milestone {delay_milestone!r} on this purchase order",
                milestone=delay_milestone, known=sorted(known))
        if known[delay_milestone] not in {"pending", "blocked"}:
            refuse("milestone_not_delayable",
                f"milestone {delay_milestone!r} is {known[delay_milestone]}; "
                "only open milestones can slip",
                milestone=delay_milestone, status=known[delay_milestone])
    if not milestones:
        return None
    anchor = milestones[0][2]
    deadline_day = (ship - anchor).days

    def on(day: int) -> str:
        return (anchor + timedelta(days=day)).isoformat()

    baseline = critical_path(_tna_nodes(milestones, anchor=anchor, as_of=as_of),
        deadline_day=deadline_day)
    projected_day = max(s.earliest_finish_day for s in baseline)
    status_by_name = {name: status for name, status, _, _ in milestones}
    planned_by_name = {name: planned for name, _, planned, _ in milestones}
    # Completed or waived milestones cannot drive the remaining finish,
    # so the named critical path is the open milestones at minimum float.
    critical_names = [
        s.name for s in baseline
        if s.critical and status_by_name[s.name] in {"pending", "blocked"}
    ]
    simulation: Payload | None = None
    if delay_milestone:
        baseline_finish = {s.name: s.earliest_finish_day for s in baseline}
        delayed = critical_path(
            _tna_nodes(milestones, anchor=anchor, as_of=as_of,
                delay_finish_day={delay_milestone: baseline_finish[delay_milestone] + delay_days}),
            deadline_day=deadline_day,
        )
        delayed_finish = {s.name: s.earliest_finish_day for s in delayed}
        delayed_projected = max(delayed_finish.values())
        simulation = {
            "delay_milestone": delay_milestone,
            "delay_days": delay_days,
            "baseline_projected_finish": on(projected_day),
            "projected_finish": on(delayed_projected),
            "buffer_days": deadline_day - delayed_projected,
            "ship_date_breaks": delayed_projected > deadline_day,
            "absorbed_days": delay_days - max(0, delayed_projected - projected_day),
            "slipped_milestones": [
                {
                    "name": s.name,
                    "baseline_finish": on(baseline_finish[s.name]),
                    "projected_finish": on(delayed_finish[s.name]),
                    "slip_days": delayed_finish[s.name] - baseline_finish[s.name],
                }
                for s in delayed
                if delayed_finish[s.name] > baseline_finish[s.name]
            ],
        }
    return {
        "assumption": "sequential_chain: milestones depend on the previous milestone in "
        "planned-date order; the planned gap is the minimum lead time; open milestones "
        "finish no earlier than planned or as_of; done milestones finish on their done "
        "date or planned date when none is recorded; waived milestones pass through",
        "anchor_date": anchor.isoformat(),
        "projected_finish": on(projected_day),
        "ship_date": ship.isoformat(),
        "buffer_days": deadline_day - projected_day,
        "ship_date_breaks": projected_day > deadline_day,
        "critical_milestones": critical_names,
        "milestones": [
            {
                "name": s.name,
                "status": status_by_name[s.name],
                "planned_date": planned_by_name[s.name].isoformat(),
                "lead_days": s.duration_days,
                "projected_start": on(s.earliest_start_day),
                "projected_finish": on(s.earliest_finish_day),
                "latest_start": on(s.latest_start_day),
                "latest_finish": on(s.latest_finish_day),
                "total_float_days": s.total_float_days,
                "critical": s.name in critical_names,
            }
            for s in baseline
        ],
        "simulation": simulation,
    }


def generate_tna(session: Session, po_id: int, *, weekend: str = "sat,sun", actor: str) -> Payload:
    """Create the TNA calendar backwards from the PO ship date.

    Existing tasks are kept (idempotent by name); only missing milestones
    are inserted, so re-running after a ship-date change reports the delta
    instead of duplicating the calendar.
    """
    generate_tna_order = fetch_record(session, "purchase-order", po_id)
    ship = v.parse_date(generate_tna_order["ship_date"], "ship_date")
    weekend_days = parse_weekend(weekend)
    created: list[Payload] = []
    existing = {
        str(row["name"])
        for row in session.fetchall("SELECT name FROM tna_tasks WHERE po_id = ?", (po_id,))
    }
    with session.transaction():
        for name, days_before in TNA_TEMPLATE:
            if name in existing:
                continue
            planned = add_business_days(ship, -days_before, weekend_days)
            task = create_record(session,
                entity("tna-task"),
                {"po_id": po_id, "name": name, "planned_date": planned.isoformat()},
            )
            created.append(task)
    return {"po": generate_tna_order["code"],
        "ship_date": ship.isoformat(),
        "created": len(created),
        "existing": len(existing),
        "rows": created,
    }


def tna_status(
    session: Session,
    po_id: int,
    *,
    as_of: date,
    delay_milestone: str = "",
    delay_days: int = 0,
) -> BoardResult:
    """TNA status board with critical-path analysis over the milestone chain.

    ``--delay-milestone CODE --delay-days N`` simulates that open
    milestone finishing N days late and reports which milestones slip
    and whether the ship date breaks; the simulation writes nothing.
    The two flags are a pair: either alone is a typed refusal.
    """
    if bool(delay_milestone) != bool(delay_days):
        fail("delay_pair_required",
            "--delay-milestone and --delay-days must be given together",
            delay_milestone=delay_milestone, delay_days=delay_days)
    if delay_milestone:
        delay_days = v.positive_int(delay_days, "delay_days", high=3650)
    tna_status_order = fetch_record(session, "purchase-order", po_id)
    tna_status_rows = session.fetchall(
        "SELECT name, owner, planned_date, done_date, status FROM tna_tasks"
        " WHERE po_id = ? ORDER BY planned_date, id", (po_id,),
    )
    overdue = []
    for row in tna_status_rows:
        planned = v.parse_date(row["planned_date"], "planned_date")
        if row["status"] in {"pending", "blocked"} and planned < as_of:
            overdue.append(
                {
                    **row,
                    "days_overdue": (as_of - planned).days,
                    "business_days_overdue": business_days_between(planned, as_of),
                }
            )
    ship = v.parse_date(tna_status_order["ship_date"], "ship_date")
    return ("late" if overdue and ship <= as_of else "at_risk" if overdue else "on_track"), {
        "po": tna_status_order["code"],
        "as_of": as_of.isoformat(),
        "ship_date": ship.isoformat(),
        "days_to_ship": (ship - as_of).days,
        "tasks": len(tna_status_rows),
        "done": sum(1 for r in tna_status_rows if r["status"] == "done"),
        "overdue": len(overdue),
        "critical_path": _critical_path_payload(
            tna_status_rows, ship=ship, as_of=as_of,
            delay_milestone=delay_milestone, delay_days=delay_days,
        ),
        "rows": overdue,
    }


def late_risk(session: Session, *, as_of: date) -> Payload:
    """Open POs whose ship date is near with matrix or audit gaps."""
    late_risk_rows = session.fetchall(
        declared_sql("SELECT po.id, po.code, po.quantity, po.ship_date, po.status,"
        " COALESCE((SELECT SUM(quantity) FROM po_lines WHERE po_id = po.id), 0) AS matrix_total,"
        " COALESCE((SELECT SUM(quantity) FROM shipments WHERE po_id = po.id"
        "   AND status IN ('loaded','in_transit','delivered')), 0) AS shipped",
        rt.ORDER_FROM, OPEN_PO_WHERE,
        " ORDER BY po.ship_date, po.id")
    )
    out = []
    for row in late_risk_rows:
        ship = v.parse_date(row["ship_date"], "ship_date")
        late_risk_days = (ship - as_of).days
        remaining = row_int(row, "quantity") - row_int(row, "shipped")
        if late_risk_days <= 14 or (remaining > 0 and late_risk_days < 0):
            out.append( { "po": row["code"],
                    "ship_date": row["ship_date"],
                    "days_to_ship": late_risk_days,
                    "ordered": row["quantity"],
                    "shipped": row["shipped"],
                    "remaining": remaining,
                    "matrix_balanced": row_int(row, "matrix_total") == row_int(row, "quantity"),
                    "verdict": "overdue"
                    if late_risk_days < 0
                    else "due_soon"
                    if late_risk_days <= 7
                    else "watch",
                }
            )
    return dated_payload( as_of,
        at_risk=len(out),
        rows=out,
    )


def close_order(
    session: Session, key: object, *, actor: str, allow_uninvoiced: bool = False) -> Payload:
    """Close a shipped order only when pieces and money reconcile.

    Shipped pieces must cover the ordered quantity and any invoice
    balance must be settled. An order with no invoice at all closes
    only when the caller explicitly allows it (for example CMT work
    billed outside the system), never by omission.
    """
    with session.transaction():
        close_order_value = fetch_record(session, "purchase-order", key)
        if close_order_value["status"] != "shipped":
            raise bad_transition(
                f"purchase-order cannot move {close_order_value['status']} -> closed",
                **{"from": str(close_order_value["status"]), "to": "closed"},
            )
        po_id = row_int(close_order_value, "id")
        ordered = row_int(close_order_value, "quantity")
        shipped = session.scalar_int(
            declared_sql(
                "SELECT COALESCE(SUM(quantity), 0) AS n FROM shipments", rt.OPEN_PO_LINES_WHERE
            ),
            (po_id,),
        )
        if shipped < ordered:
            refuse("shipment_short",
                f"shipped {shipped} of {ordered} pieces; order stays open",
                ordered=ordered,
                shipped=shipped,
                short=ordered - shipped,
            )
        close_order_invoices = session.fetch_aggregate(
            "SELECT COUNT(*) AS invoices,"
            " COALESCE(SUM(amount_cents - paid_cents), 0) AS outstanding"
            " FROM invoices WHERE po_id = ? AND status != 'void'", (po_id,),
        )
        invoice_count = row_int(close_order_invoices, "invoices")
        outstanding = row_int(close_order_invoices, "outstanding")
        if outstanding:
            refuse("invoice_outstanding",
                f"invoice balance {outstanding} cents is still outstanding",
                outstanding_cents=outstanding,
            )
        if not invoice_count and not allow_uninvoiced:
            refuse("invoice_missing",
                "order has no invoice; pass --allow-uninvoiced to close anyway",
                po=str(close_order_value["code"]),
            )
        session.transition("purchase_orders", po_id, "closed",
            action="purchase-order.close", expect_status="shipped",
        )
        result = fetch_record(session, "purchase-order", po_id)
        result["shipped_pieces"] = shipped
        result["invoices"] = invoice_count
        result["outstanding_cents"] = outstanding
        return result
