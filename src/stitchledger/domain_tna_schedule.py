"""TNA scheduling engines: critical-path milestones and sewing capacity.

Pure computation over declared milestone networks and the shared
sewing-minute pool, plus the critical-path board payload built from
stored TNA rows. Order commands and the capacity board's database
gathering live in :mod:`stitchledger.domain_tna`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.errors import fail, refuse
from stitchledger.render import Payload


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
            refuse(
                "cpm_duplicate_milestone",
                f"milestone {node.name!r} is declared twice",
                milestone=node.name,
            )
        if node.duration_days < 0:
            fail(
                "out_of_range",
                f"milestone {node.name!r} has a negative duration",
                milestone=node.name,
                duration_days=node.duration_days,
            )
        if node.release_finish_day is not None and node.fixed_finish_day is not None:
            refuse(
                "cpm_conflicting_finish",
                f"milestone {node.name!r} states both a release and a fixed finish",
                milestone=node.name,
            )
        by_name[node.name] = node
    successors: dict[str, list[str]] = {name: [] for name in by_name}
    indegree: dict[str, int] = {}
    for node in nodes:
        for predecessor in node.predecessors:
            if predecessor not in by_name:
                refuse(
                    "cpm_unknown_predecessor",
                    f"milestone {node.name!r} depends on unknown {predecessor!r}",
                    milestone=node.name,
                    predecessor=predecessor,
                )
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
        latest_finish[name] = min((latest_start[s] for s in successors[name]), default=deadline_day)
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
            node = MilestoneNode(
                name, gap, predecessors, fixed_finish_day=((done or planned) - anchor).days
            )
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


def critical_path_payload(
    rows: list[dict[str, object]], *, ship: date, as_of: date, delay_milestone: str, delay_days: int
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
            refuse(
                "unknown_milestone",
                f"no TNA milestone {delay_milestone!r} on this purchase order",
                milestone=delay_milestone,
                known=sorted(known),
            )
        if known[delay_milestone] not in {"pending", "blocked"}:
            refuse(
                "milestone_not_delayable",
                f"milestone {delay_milestone!r} is {known[delay_milestone]}; "
                "only open milestones can slip",
                milestone=delay_milestone,
                status=known[delay_milestone],
            )
    if not milestones:
        return None
    anchor = milestones[0][2]
    deadline_day = (ship - anchor).days

    def on(day: int) -> str:
        return (anchor + timedelta(days=day)).isoformat()

    baseline = critical_path(
        _tna_nodes(milestones, anchor=anchor, as_of=as_of), deadline_day=deadline_day
    )
    projected_day = max(s.earliest_finish_day for s in baseline)
    status_by_name = {name: status for name, status, _, _ in milestones}
    planned_by_name = {name: planned for name, _, planned, _ in milestones}
    # Completed or waived milestones cannot drive the remaining finish,
    # so the named critical path is the open milestones at minimum float.
    critical_names = [
        s.name for s in baseline if s.critical and status_by_name[s.name] in {"pending", "blocked"}
    ]
    simulation: Payload | None = None
    if delay_milestone:
        baseline_finish = {s.name: s.earliest_finish_day for s in baseline}
        delayed = critical_path(
            _tna_nodes(
                milestones,
                anchor=anchor,
                as_of=as_of,
                delay_finish_day={delay_milestone: baseline_finish[delay_milestone] + delay_days},
            ),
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


@dataclass(frozen=True)
class CapacityJob:
    """One order's remaining sewing work competing for the shared pool.

    ``work_minutes`` is exact Decimal standard minutes still to sew;
    ``release_date`` is the first day sewing may start; ``tail_days``
    is the planned finishing-to-ship lead time after sewing completes,
    so projected ship is sewing finish plus tail.
    """

    code: str
    ship_date: date
    release_date: date
    work_minutes: Decimal
    tail_days: int = 0


@dataclass(frozen=True)
class CapacityAllocation:
    """Resource-constrained placement of one job on the shared pool."""

    code: str
    start_date: date
    finish_date: date
    projected_ship_date: date
    unconstrained_ship_date: date
    wait_days: int
    ship_slip_days: int
    capacity_induced_slip_days: int


# A placement spanning more than ten years is a data problem (a tiny
# pool against a huge book), refused rather than simulated day by day.
_CAPACITY_HORIZON_DAYS = 3650


def resource_constrained_schedule(
    jobs: tuple[CapacityJob, ...], *, daily_capacity_minutes: Decimal
) -> tuple[CapacityAllocation, ...]:
    """Serial schedule generation over one shared daily minute pool.

    Jobs are placed in earliest-ship-date order (code breaks ties) —
    the priority rule is stated, never hidden — and each job takes the
    earliest pool minutes on or after its release date, backfilling
    days a higher-priority job released too late to use. That is what
    makes delay propagate: minutes an early order consumes are minutes
    a later order waits for, and ``capacity_induced_slip_days`` prices
    the sharing by comparing each projected ship date with the same
    job alone on the full pool. Calendar days are all working days;
    the pool already states operators, shift and efficiency. A
    duplicate code, negative work or tail, a non-positive pool, or a
    placement beyond the horizon is a typed refusal.
    """
    if daily_capacity_minutes <= 0:
        refuse(
            "no_sewing_capacity",
            "daily sewing capacity must be positive to schedule against",
            daily_capacity_minutes=str(daily_capacity_minutes),
        )
    seen: set[str] = set()
    for job in jobs:
        if job.code in seen:
            refuse(
                "capacity_duplicate_order", f"order {job.code!r} is scheduled twice", po=job.code
            )
        seen.add(job.code)
        if job.work_minutes < 0 or job.tail_days < 0:
            fail(
                "out_of_range",
                f"order {job.code!r} has negative work or tail",
                po=job.code,
                work_minutes=str(job.work_minutes),
                tail_days=job.tail_days,
            )
    used: dict[date, Decimal] = {}
    placed: dict[str, CapacityAllocation] = {}
    for job in sorted(jobs, key=lambda j: (j.ship_date, j.code)):
        alone_days = int(
            (job.work_minutes / daily_capacity_minutes).to_integral_value(rounding=ROUND_CEILING)
        )
        unconstrained_finish = job.release_date + timedelta(days=max(alone_days - 1, 0))
        remaining = job.work_minutes
        day = job.release_date
        start = finish = job.release_date
        started = remaining == 0
        while remaining > 0:
            if (day - job.release_date).days > _CAPACITY_HORIZON_DAYS:
                refuse(
                    "capacity_horizon_exceeded",
                    f"order {job.code!r} cannot finish within "
                    f"{_CAPACITY_HORIZON_DAYS} days of its release on this pool",
                    po=job.code,
                    release_date=job.release_date.isoformat(),
                )
            available = daily_capacity_minutes - used.get(day, Decimal(0))
            if available > 0:
                taken = min(available, remaining)
                used[day] = used.get(day, Decimal(0)) + taken
                remaining -= taken
                if not started:
                    start, started = day, True
                finish = day
            day += timedelta(days=1)
        projected = finish + timedelta(days=job.tail_days)
        unconstrained = unconstrained_finish + timedelta(days=job.tail_days)
        placed[job.code] = CapacityAllocation(
            code=job.code,
            start_date=start,
            finish_date=finish,
            projected_ship_date=projected,
            unconstrained_ship_date=unconstrained,
            wait_days=(start - job.release_date).days,
            ship_slip_days=max(0, (projected - job.ship_date).days),
            capacity_induced_slip_days=(projected - unconstrained).days,
        )
    return tuple(placed[job.code] for job in jobs)
