"""Attendance impact, skill coverage and training gaps.

A line's roster is not its attendance: production entries record
operators present per hour, so absenteeism and its piece cost can be
measured instead of guessed. Skill coverage shows where one absent
operator stops a grade entirely, and the training plan prices the
efficiency gap to a stated target in sessions, assuming a realistic
gain per session rather than instant mastery. With ``--optimise`` the
skill-matrix leaf also simulates a shift roster over a stated horizon:
active operators are assigned to line shifts respecting skill grade,
one shift per day, rest days and an overtime cap, minimising priced
overtime plus priced shortfall exactly (min-cost flow). It writes
nothing; the assignments are a plan to read, not a roster change.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass
from decimal import Decimal
from typing import cast

from stitchledger import validate as v
from stitchledger.boards import declared_rows
from stitchledger.domain_incentives import validate_period
from stitchledger.errors import fail
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int

TRAINING_GAIN_BP_PER_SESSION = 500
GRADES = ("A", "B", "C", "D")
# Exact-solver bounds, stated rather than silently degrading to a
# heuristic: beyond them the simulation refuses with its size.
MAX_DEMAND_SLOTS = 2000
MAX_OPERATORS = 600
MAX_ASSIGNMENT_EDGES = 300_000


@dataclass(frozen=True)
class RosterOperator:
    """One active operator the optimiser may assign."""

    code: str
    home_line: str
    grade: str
    efficiency_bp: int


@dataclass(frozen=True)
class RosterLine:
    """One active line's per-shift demand and planned grade mix.

    ``grade_counts`` is the rostered (active plus absent) grade mix;
    it states the skill shape each shift must reproduce, scaled to the
    declared headcount. Absent operators shape demand but cannot be
    assigned, which is exactly how an absence becomes a shortfall.
    """

    code: str
    declared_operators: int
    shift_minutes: int
    grade_counts: dict[str, int]


@dataclass(frozen=True)
class RosterTerms:
    """Stated horizon and prices for one roster simulation."""

    days: int
    shifts_per_day: int
    standard_shifts: int
    overtime_cap_shifts: int
    min_rest_days: int
    overtime_cost_cents: int
    shortfall_penalty_cents: int


def grade_bands(line: RosterLine) -> dict[str, int]:
    """Per-shift slots by required grade, scaled to declared headcount.

    Largest-remainder scaling of the rostered mix, remainder ties to
    the higher grade so scaling never dilutes skill first. A line with
    no rostered operators demands the declared headcount at grade D:
    anyone may fill it, and the shortfall is a headcount fact, not a
    skill invention.
    """
    rostered = sum(line.grade_counts.get(grade, 0) for grade in GRADES)
    if rostered == 0:
        return {"D": line.declared_operators}
    bands: dict[str, int] = {}
    remainders: list[tuple[int, int, str]] = []
    for rank, grade in enumerate(GRADES):
        exact = line.declared_operators * line.grade_counts.get(grade, 0)
        bands[grade] = exact // rostered
        remainders.append((-(exact % rostered), rank, grade))
    leftover = line.declared_operators - sum(bands.values())
    for _neg_remainder, _rank, grade in sorted(remainders)[:leftover]:
        bands[grade] += 1
    return {grade: count for grade, count in bands.items() if count}


class _MinCostFlow:
    """Successive shortest paths with potentials; integer costs/caps.

    Edges are ``[to, reverse_index, capacity, cost]`` lists so residual
    capacity can be read back to recover which assignment edges the
    optimal flow used, including after later augmentations reroute it.
    """

    def __init__(self, nodes: int) -> None:
        self.graph: list[list[list[int]]] = [[] for _ in range(nodes)]

    def add_edge(self, source: int, target: int, capacity: int, cost: int) -> tuple[int, int]:
        """Add a forward/residual pair; return a handle to the forward edge."""
        forward = [target, len(self.graph[target]), capacity, cost]
        backward = [source, len(self.graph[source]), 0, -cost]
        self.graph[source].append(forward)
        self.graph[target].append(backward)
        return source, len(self.graph[source]) - 1

    def residual(self, handle: tuple[int, int]) -> int:
        node, index = handle
        return self.graph[node][index][2]

    def send(self, source: int, sink: int, amount: int) -> None:
        """Send exactly ``amount`` units at minimum total cost."""
        nodes = len(self.graph)
        potential = [0] * nodes
        sent = 0
        while sent < amount:
            dist: list[int | None] = [None] * nodes
            previous: list[tuple[int, int] | None] = [None] * nodes
            dist[source] = 0
            queue: list[tuple[int, int]] = [(0, source)]
            while queue:
                settled, node = heapq.heappop(queue)
                known = dist[node]
                if known is not None and settled > known:
                    continue
                for index, edge in enumerate(self.graph[node]):
                    if edge[2] <= 0:
                        continue
                    candidate = settled + edge[3] + potential[node] - potential[edge[0]]
                    reached = dist[edge[0]]
                    if reached is None or candidate < reached:
                        dist[edge[0]] = candidate
                        previous[edge[0]] = (node, index)
                        heapq.heappush(queue, (candidate, edge[0]))
            if dist[sink] is None:  # pragma: no cover - dummy edge always connects
                fail("roster_infeasible", "roster simulation graph is disconnected")
            for node in range(nodes):
                reached = dist[node]
                if reached is not None:
                    potential[node] += reached
            bottleneck = amount - sent
            node = sink
            while node != source:
                step = previous[node]
                assert step is not None
                bottleneck = min(bottleneck, self.graph[step[0]][step[1]][2])
                node = step[0]
            node = sink
            while node != source:
                step = previous[node]
                assert step is not None
                edge = self.graph[step[0]][step[1]]
                edge[2] -= bottleneck
                self.graph[node][edge[1]][2] += bottleneck
                node = step[0]
            sent += bottleneck


@dataclass(frozen=True)
class _SlotGroup:
    """Identical slots: one line, day, shift and required grade."""

    line: RosterLine
    day: int
    shift: int
    required_grade: str
    slots: int


def roster_optimisation(
    operators: list[RosterOperator], lines: list[RosterLine], terms: RosterTerms
) -> Payload:
    """Exact roster simulation minimising overtime plus shortfall cost.

    Every line shift demands its declared headcount split into the
    grade bands of :func:`grade_bands`; an operator may fill a slot
    only at or above its required grade, at most one shift per day,
    at most ``days - min_rest_days`` shifts in the horizon, and at
    most ``overtime_cap_shifts`` beyond ``standard_shifts``. Sending
    flow equal to total demand, with a priced dummy edge for each
    unfilled slot, makes the min-cost flow optimum exactly the
    minimum of ``shortfall_penalty_cents * shortfall_slots +
    overtime_cost_cents * overtime_shifts``. Equal-cost plans prefer
    the home line, an exact grade match and higher efficiency via
    tie costs scaled below one cent of objective, so they can never
    trade against the stated prices.
    """
    bands_by_line = {line.code: grade_bands(line) for line in lines}
    groups = [
        _SlotGroup(line, day, shift, grade, count)
        for line in lines
        for day in range(1, terms.days + 1)
        for shift in range(1, terms.shifts_per_day + 1)
        for grade, count in bands_by_line[line.code].items()
    ]
    demand = sum(group.slots for group in groups)
    edges_estimate = len(operators) * terms.days * len(groups)
    if (
        demand > MAX_DEMAND_SLOTS
        or len(operators) > MAX_OPERATORS
        or (edges_estimate > MAX_ASSIGNMENT_EDGES)
    ):
        fail(
            "optimisation_too_large",
            "roster simulation exceeds the exact-solver bound; "
            "shorten the horizon or split the factory",
            demand_slots=demand,
            operators=len(operators),
            assignment_edges=edges_estimate,
        )
    max_shifts = terms.days - terms.min_rest_days
    standard_cap = min(terms.standard_shifts, max_shifts)
    overtime_cap = min(terms.overtime_cap_shifts, max_shifts - standard_cap)
    # Node layout: source, sink, operator tiers, operator-days, groups.
    tier_base = 2
    # Operator-days are split in/out with a capacity-1 bridge, so the
    # standard and overtime tiers together still allow one shift a day.
    day_base = tier_base + 2 * len(operators)
    group_base = day_base + 2 * len(operators) * terms.days
    flow = _MinCostFlow(group_base + len(groups))
    scale = 9 * demand + 1
    flow.add_edge(0, 1, demand, terms.shortfall_penalty_cents * scale)
    for index, group in enumerate(groups):
        flow.add_edge(group_base + index, 1, group.slots, 0)
    handles: list[tuple[tuple[int, int], int, int, int, _SlotGroup]] = []
    for op_index, operator in enumerate(operators):
        for tier, (capacity, unit_cost) in enumerate(
            ((standard_cap, 0), (overtime_cap, terms.overtime_cost_cents))
        ):
            tier_node = tier_base + 2 * op_index + tier
            flow.add_edge(0, tier_node, capacity, unit_cost * scale)
            for day in range(terms.days):
                flow.add_edge(tier_node, day_base + 2 * (op_index * terms.days + day), 1, 0)
        for day in range(terms.days):
            day_in = day_base + 2 * (op_index * terms.days + day)
            flow.add_edge(day_in, day_in + 1, 1, 0)
            day_node = day_in + 1
            for group_index, group in enumerate(groups):
                if group.day != day + 1:
                    continue
                surplus = GRADES.index(group.required_grade) - GRADES.index(operator.grade)
                if surplus < 0:
                    continue
                tie = (
                    (0 if operator.home_line == group.line.code else 2)
                    + surplus
                    + (10000 - operator.efficiency_bp) // 2500
                )
                handle = flow.add_edge(day_node, group_base + group_index, 1, tie)
                handles.append((handle, op_index, day + 1, group_index, group))
    flow.send(0, 1, demand)
    # Both tiers feed the same operator-day bridge, so which tier paid
    # for an assignment is recovered by counting: an operator's first
    # ``standard_cap`` assignments (chronologically) are standard, the
    # rest overtime. The solver never spends overtime while standard
    # capacity is idle because overtime is priced above zero.
    assignments: list[Payload] = []
    per_operator: dict[int, list[Payload]] = {index: [] for index in range(len(operators))}
    filled: dict[int, int] = {}
    for handle, op_index, day, group_index, group in handles:
        if flow.residual(handle):
            continue
        operator = operators[op_index]
        row: Payload = {
            "operator_code": operator.code,
            "operator_grade": operator.grade,
            "home_line": operator.home_line,
            "line_code": group.line.code,
            "day": day,
            "shift": group.shift,
            "required_grade": group.required_grade,
            "shift_minutes": group.line.shift_minutes,
            "transferred": operator.home_line != group.line.code,
            "overtime": False,
        }
        per_operator[op_index].append(row)
        filled[group_index] = filled.get(group_index, 0) + 1
    overtime_shifts = 0
    overtime_minutes = 0
    operator_rows: list[Payload] = []
    for op_index, operator in enumerate(operators):
        rows = sorted(
            per_operator[op_index],
            key=lambda row: (int(str(row["day"])), int(str(row["shift"])), str(row["line_code"])),
        )
        for position, row in enumerate(rows):
            if position >= standard_cap:
                row["overtime"] = True
                overtime_shifts += 1
                overtime_minutes += int(str(row["shift_minutes"]))
        assignments.extend(rows)
        operator_rows.append(
            {
                "operator_code": operator.code,
                "grade": operator.grade,
                "home_line": operator.home_line,
                "assigned_shifts": len(rows),
                "standard_shifts_used": min(len(rows), standard_cap),
                "overtime_shifts": max(len(rows) - standard_cap, 0),
                "rest_days": terms.days - len(rows),
                "transferred_shifts": sum(1 for row in rows if row["transferred"]),
            }
        )
    assignments.sort(
        key=lambda row: (
            int(str(row["day"])),
            int(str(row["shift"])),
            str(row["line_code"]),
            str(row["operator_code"]),
        )
    )
    shortfall = demand - len(assignments)
    unfilled: dict[tuple[str, str], int] = {}
    coverage: dict[str, dict[str, int]] = {
        line.code: {"required_slots": 0, "assigned_slots": 0, "shortfall_slots": 0}
        for line in lines
    }
    for group_index, group in enumerate(groups):
        got = filled.get(group_index, 0)
        coverage[group.line.code]["required_slots"] += group.slots
        coverage[group.line.code]["assigned_slots"] += got
        coverage[group.line.code]["shortfall_slots"] += group.slots - got
        if group.slots > got:
            key = (group.line.code, group.required_grade)
            unfilled[key] = unfilled.get(key, 0) + group.slots - got
    shortfall_cost = shortfall * terms.shortfall_penalty_cents
    overtime_cost = overtime_shifts * terms.overtime_cost_cents
    return {
        "simulation": True,
        "optimised_verdict": "shortfall" if shortfall else "covered",
        "objective_rule": "minimise shortfall_penalty_cents*shortfall_slots"
        " + overtime_cost_cents*overtime_shifts",
        "days": terms.days,
        "shifts_per_day": terms.shifts_per_day,
        "standard_shifts": terms.standard_shifts,
        "overtime_cap_shifts": terms.overtime_cap_shifts,
        "min_rest_days": terms.min_rest_days,
        "max_shifts_per_operator": max_shifts,
        "overtime_cost_cents": terms.overtime_cost_cents,
        "shortfall_penalty_cents": terms.shortfall_penalty_cents,
        "demand_slots": demand,
        "assigned_slots": len(assignments),
        "shortfall_slots": shortfall,
        "overtime_shifts": overtime_shifts,
        "overtime_minutes": overtime_minutes,
        "shortfall_cost_cents": shortfall_cost,
        "overtime_total_cents": overtime_cost,
        "objective_cents": shortfall_cost + overtime_cost,
        "grade_bands": [
            {"line_code": line.code, "required_grade": grade, "slots_per_shift": count}
            for line in lines
            for grade, count in bands_by_line[line.code].items()
        ],
        "coverage": [{"line_code": code, **counts} for code, counts in coverage.items()],
        "unfilled_by_grade": [
            {"line_code": code, "required_grade": grade, "shortfall_slots": count}
            for (code, grade), count in sorted(unfilled.items())
        ],
        "operators": operator_rows,
        "assignments": assignments,
    }


def _roster_inputs(session: Session) -> tuple[list[RosterOperator], list[RosterLine]]:
    """Active operators and active lines with rostered grade mix."""
    grade_rows = session.fetchall(
        "SELECT l.code AS line_code, o.skill_grade, COUNT(*) AS operators"
        " FROM line_operators o JOIN sewing_lines l ON l.id = o.line_id"
        " WHERE o.status IN ('active', 'absent') AND l.status = 'active'"
        " GROUP BY l.code, o.skill_grade",
        (),
    )
    mixes: dict[str, dict[str, int]] = {}
    for row in grade_rows:
        mixes.setdefault(str(row["line_code"]), {})[str(row["skill_grade"])] = row_int(
            row, "operators"
        )
    lines = [
        RosterLine(
            code=str(row["code"]),
            declared_operators=row_int(row, "operators"),
            shift_minutes=row_int(row, "shift_minutes"),
            grade_counts=mixes.get(str(row["code"]), {}),
        )
        for row in session.fetchall(
            "SELECT code, operators, shift_minutes FROM sewing_lines"
            " WHERE status = 'active' ORDER BY code",
            (),
        )
    ]
    operators = [
        RosterOperator(
            code=str(row["operator_code"]),
            home_line=str(row["line_code"]),
            grade=str(row["skill_grade"]),
            efficiency_bp=row_int(row, "efficiency_bp"),
        )
        for row in session.fetchall(
            "SELECT o.operator_code, o.skill_grade, o.efficiency_bp, l.code AS line_code"
            " FROM line_operators o JOIN sewing_lines l ON l.id = o.line_id"
            " WHERE o.status = 'active' ORDER BY o.operator_code",
            (),
        )
    ]
    return operators, lines


def attendance_impact(session: Session, line_id: int, *, period: str) -> BoardResult:
    """Absenteeism and estimated lost pieces for a line in one month.

    Lost pieces apply the demonstrated pieces-per-operator-hour to the
    missing operator-hours, so the estimate uses the line's own rate.
    """
    attendance_period = validate_period(period)
    attendance_line = fetch_record(session, "sewing-line", line_id)
    roster = row_int(attendance_line, "operators")
    row = session.fetch_aggregate(
        "SELECT COUNT(*) AS entry_hours, COALESCE(SUM(produced), 0) AS produced,"
        " COALESCE(SUM(defects), 0) AS defects,"
        " COALESCE(SUM(operators_present), 0) AS present_hours"
        " FROM production_entries WHERE line_id = ? AND substr(entry_date, 1, 7) = ?",
        (line_id, attendance_period),
    )
    entry_hours = row_int(row, "entry_hours")
    present_hours = row_int(row, "present_hours")
    produced = row_int(row, "produced")
    expected_hours = roster * entry_hours
    missing_hours = max(expected_hours - present_hours, 0)
    attendance_impact_rate = Decimal(produced) / present_hours if present_hours else Decimal(0)
    lost = int((attendance_impact_rate * missing_hours).quantize(Decimal("1")))
    absenteeism = v.percent_text(missing_hours, expected_hours) if expected_hours else "0.00"
    return (
        "high_absence" if expected_hours and missing_hours * 10 > expected_hours else "normal"
    ), {
        "line_code": attendance_line["code"],
        "period": attendance_period,
        "roster_operators": roster,
        "entry_hours": entry_hours,
        "present_operator_hours": present_hours,
        "missing_operator_hours": missing_hours,
        "absenteeism_pct": absenteeism,
        "produced": produced,
        "pieces_per_operator_hour": v.quantize(attendance_impact_rate, "0.01"),
        "estimated_lost_pieces": lost,
    }


_ROSTER_DEFAULTS = (5, 1, 5, 2, 0, 0, 0)


def skill_matrix(
    session: Session,
    *,
    optimise: bool = False,
    days: int = 5,
    shifts_per_day: int = 1,
    standard_shifts: int = 5,
    overtime_cap_shifts: int = 2,
    min_rest_days: int = 0,
    overtime_cost_cents: int = 0,
    shortfall_penalty_cents: int = 0,
) -> BoardResult:
    """Active operators by line and skill grade with single-cover risk.

    ``--optimise`` adds the roster simulation of
    :func:`roster_optimisation` under the stated horizon and prices;
    its terms are stated arguments, never silently ignored, and both
    prices must be positive because at zero the objective would spend
    overtime or accept shortfall for free. The base matrix and its
    verdict are unchanged, and nothing is written.
    """
    if not isinstance(optimise, bool):
        fail("bad_boolean", "optimise must be a switch", field="optimise")
    terms = RosterTerms(
        days=v.positive_int(days, "days", high=14),
        shifts_per_day=v.positive_int(shifts_per_day, "shifts_per_day", high=3),
        standard_shifts=v.nonnegative_int(standard_shifts, "standard_shifts", high=14),
        overtime_cap_shifts=v.nonnegative_int(overtime_cap_shifts, "overtime_cap_shifts", high=14),
        min_rest_days=v.nonnegative_int(min_rest_days, "min_rest_days", high=14),
        overtime_cost_cents=v.nonnegative_int(overtime_cost_cents, "overtime_cost_cents"),
        shortfall_penalty_cents=v.nonnegative_int(
            shortfall_penalty_cents, "shortfall_penalty_cents"
        ),
    )
    stated = (
        terms.days,
        terms.shifts_per_day,
        terms.standard_shifts,
        terms.overtime_cap_shifts,
        terms.min_rest_days,
        terms.overtime_cost_cents,
        terms.shortfall_penalty_cents,
    )
    if not optimise and stated != _ROSTER_DEFAULTS:
        fail(
            "optimisation_terms_without_optimise",
            "horizon, rest, overtime and penalty terms apply only with --optimise",
        )
    if optimise:
        if terms.shortfall_penalty_cents == 0:
            fail(
                "optimisation_needs_penalty",
                "--optimise needs a positive --shortfall-penalty-cents:"
                " at zero every filled slot only adds cost",
            )
        if terms.overtime_cost_cents == 0:
            fail(
                "optimisation_needs_overtime_cost",
                "--optimise needs a positive --overtime-cost-cents:"
                " at zero overtime would be spent without a price",
            )
        if terms.min_rest_days >= terms.days:
            fail(
                "rest_days_cover_horizon",
                f"min_rest_days {terms.min_rest_days} leaves no working day"
                f" in a {terms.days}-day horizon",
                min_rest_days=terms.min_rest_days,
                days=terms.days,
            )
        if terms.standard_shifts > terms.days:
            fail(
                "standard_shifts_exceed_horizon",
                f"standard_shifts {terms.standard_shifts} exceeds one shift"
                f" per day over {terms.days} days, so overtime could never bind",
                standard_shifts=terms.standard_shifts,
                days=terms.days,
            )
    matrix = declared_rows(
        session,
        "SELECT l.code AS line_code, o.skill_grade, COUNT(*) AS operators,"
        " dec_round(dec_avg(o.efficiency_bp), 0) AS avg_efficiency_bp"
        " FROM line_operators o JOIN sewing_lines l ON l.id = o.line_id"
        " WHERE o.status = 'active' AND l.status = 'active'"
        " GROUP BY l.code, o.skill_grade ORDER BY l.code, o.skill_grade",
        (),
        "line_code;skill_grade;operators;"
        "avg_efficiency_bp=int(avg_efficiency_bp or 0);single_cover=operators == 1",
        "'single_cover_risk' if n_where('single_cover', True) else 'covered'",
        "single_cover=[{'line_code': e['line_code'], 'skill_grade': e['skill_grade']}"
        " for e in entries if e['single_cover']]",
    )
    verdict, payload = cast("tuple[str, Payload]", matrix)
    if optimise:
        operators, lines = _roster_inputs(session)
        payload["optimisation"] = roster_optimisation(operators, lines, terms)
    return verdict, payload


def training_plan(session: Session, *, target_efficiency_bp: int) -> BoardResult:
    """Operators below a target efficiency with sessions to close the gap."""
    target = v.bp_range(target_efficiency_bp, "target_efficiency_bp")
    return declared_rows(
        session,
        "SELECT l.code AS line_code, o.operator_code, o.name, o.skill_grade,"
        " o.efficiency_bp FROM line_operators o"
        " JOIN sewing_lines l ON l.id = o.line_id"
        " WHERE o.status = 'active' AND o.efficiency_bp < ?"
        " ORDER BY o.efficiency_bp, l.code, o.operator_code",
        (target,),
        "line_code;operator_code;name;skill_grade;efficiency_bp;"
        "_gap=target - efficiency_bp;gap_bp=_gap;"
        "sessions_needed=-(-_gap // gain)",
        "'training_needed' if entries else 'at_target'",
        "target_efficiency_bp=target;gain_bp_per_session=gain;"
        "operators_below_target=len(entries);total_sessions=total('sessions_needed')",
        extra={"target": target, "gain": TRAINING_GAIN_BP_PER_SESSION},
    )
