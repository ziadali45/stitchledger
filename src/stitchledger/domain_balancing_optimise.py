"""Skill-constrained assignment optimisation and target simulation.

Given a line, the balance proposes a named-operator assignment: a
greedy longest-processing-time heuristic under the skill constraint
(an operator may staff only operations at or below their grade), with
balance efficiency before and after. Given a target output per shift,
it simulates the operators each operation would need. Both are
read-only simulations; neither writes an assignment.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_CEILING, Decimal
from typing import NamedTuple

from stitchledger import validate as v
from stitchledger.errors import refuse
from stitchledger.render import Payload

GRADE_RANK = {"A": 4, "B": 3, "C": 2, "D": 1}

# A station running below this share of pitch leaves its operators
# waiting on the bottleneck for the rest of every cycle.
UNDERLOADED_PCT = Decimal(75)


class BalancingOperation(NamedTuple):
    seq: int
    name: str
    grade: str
    smv: Decimal


class BalancingOperator(NamedTuple):
    code: str
    grade: str
    # Exact efficiency fraction (basis points / 10000 at the boundary).
    efficiency: Decimal


class AssignmentProposal(NamedTuple):
    # Operators per operation, in operation order.
    assignments: tuple[tuple[BalancingOperator, ...], ...]
    # (operator, reason) pairs the constraint left unassigned.
    idle: tuple[tuple[BalancingOperator, str], ...]
    # Indices of operations with work but no eligible operator.
    unstaffed: tuple[int, ...]
    # Station cycle per operation; None where unstaffed.
    cycles: tuple[Decimal | None, ...]
    # Bottleneck cycle; None while any operation is unstaffed, since
    # the line then produces nothing however fast the rest runs.
    pitch: Decimal | None
    bottleneck_index: int | None


def _rank(grade: str) -> int:
    rank = GRADE_RANK.get(grade)
    if rank is None:
        refuse("bad_skill_grade", f"unknown skill grade {grade!r}")
    return rank


def propose_assignment(
    operations: Sequence[BalancingOperation],
    roster: Sequence[BalancingOperator],
) -> AssignmentProposal:
    """Greedy skill-constrained assignment minimising bottleneck cycle.

    Longest-processing-time in station form: unmanned operations are
    staffed hardest-grade first, then each remaining operator joins
    the station with the currently highest cycle time (SMV over the
    summed efficiency of its operators), taking the lowest sufficient
    grade so scarce high-grade operators stay available for the
    operations only they can staff.

    This is a heuristic, stated as one in the payload. It never
    backtracks: an early manning choice can strand a strong operator
    on a light station, and with mixed efficiencies or tight grade
    scarcity the true optimum can differ. What it guarantees is only
    feasibility (grade constraint honoured, every assignable operator
    placed) and a bottleneck no worse than the greedy path found;
    the before/after figures let the reader judge the gain, which
    can be negative when the skill constraint binds harder than the
    unconstrained proportional baseline.
    """
    for operation in operations:
        _rank(operation.grade)
        if operation.smv < 0:
            refuse("bad_bulletin", "operation SMV must not be negative")
    work = [index for index, operation in enumerate(operations) if operation.smv > 0]
    if not work:
        refuse("bad_bulletin", "operation SMV total must be positive")
    lightest_rank = min(_rank(operations[index].grade) for index in work)
    pool: list[BalancingOperator] = []
    idle: list[tuple[BalancingOperator, str]] = []
    for operator in roster:
        if operator.efficiency < 0:
            refuse("bad_efficiency", "operator efficiency must not be negative")
        if operator.efficiency == 0:
            idle.append((operator, "zero_efficiency"))
        elif _rank(operator.grade) < lightest_rank:
            idle.append((operator, "grade_below_all_operations"))
        else:
            pool.append(operator)
    assignments: list[list[BalancingOperator]] = [[] for _ in operations]
    capacity = [Decimal(0) for _ in operations]

    def station_key(index: int) -> tuple[int, int, Decimal, Decimal, int]:
        operation = operations[index]
        if capacity[index] == 0:
            # Manning first, hardest grade first: a station with
            # nobody stops the line, whatever its SMV.
            return (0, -_rank(operation.grade), Decimal(0), -operation.smv, operation.seq)
        cycle = operation.smv / capacity[index]
        return (1, 0, -cycle, -operation.smv, operation.seq)

    while pool:
        eligible = [
            index
            for index in work
            if any(_rank(op.grade) >= _rank(operations[index].grade) for op in pool)
        ]
        if not eligible:
            idle.extend((operator, "no_eligible_operation") for operator in pool)
            break
        chosen = min(eligible, key=station_key)
        needed_rank = _rank(operations[chosen].grade)
        operator = min(
            (op for op in pool if _rank(op.grade) >= needed_rank),
            key=lambda op: (_rank(op.grade), -op.efficiency, op.code),
        )
        pool.remove(operator)
        assignments[chosen].append(operator)
        capacity[chosen] += operator.efficiency
    cycles: list[Decimal | None] = []
    unstaffed: list[int] = []
    for index, operation in enumerate(operations):
        if operation.smv == 0:
            cycles.append(Decimal(0))
        elif capacity[index] > 0:
            cycles.append(operation.smv / capacity[index])
        else:
            cycles.append(None)
            unstaffed.append(index)
    if unstaffed:
        bottleneck = min(
            unstaffed,
            key=lambda i: (-_rank(operations[i].grade), -operations[i].smv, operations[i].seq),
        )
        pitch = None
    else:
        bottleneck = min(
            work,
            key=lambda i: (-(cycles[i] or Decimal(0)), -operations[i].smv, operations[i].seq),
        )
        pitch = cycles[bottleneck]
    return AssignmentProposal(
        assignments=tuple(tuple(station) for station in assignments),
        idle=tuple(sorted(idle, key=lambda pair: pair[0].code)),
        unstaffed=tuple(unstaffed),
        cycles=tuple(cycles),
        pitch=pitch,
        bottleneck_index=bottleneck,
    )


def optimisation_payload(
    operations: Sequence[BalancingOperation],
    roster: Sequence[BalancingOperator],
    proposal: AssignmentProposal,
    *,
    line_code: object,
    pitch_before: Decimal,
    theoretical_pitch: Decimal,
    shift_minutes: int,
) -> Payload:
    pitch_after = proposal.pitch
    rows: list[Payload] = []
    underloaded: list[Payload] = []
    for operation, station, cycle in zip(
        operations, proposal.assignments, proposal.cycles, strict=True
    ):
        utilisation = (
            cycle / pitch_after * 100 if cycle is not None and pitch_after else None
        )
        rows.append(
            {
                "seq": operation.seq,
                "operation": operation.name,
                "grade": operation.grade,
                "smv_minutes": str(operation.smv),
                "operators": [operator.code for operator in station],
                "operator_grades": [operator.grade for operator in station],
                "capacity": str(sum((op.efficiency for op in station), Decimal(0))),
                "cycle_minutes": (
                    str(v.quantize(cycle, "0.0001")) if cycle is not None else None
                ),
                "utilisation_pct": (
                    str(v.quantize(utilisation, "0.01")) if utilisation is not None else None
                ),
                "idle_minutes_per_cycle": (
                    str(v.quantize(pitch_after - cycle, "0.0001"))
                    if cycle is not None and pitch_after
                    else None
                ),
            }
        )
        if utilisation is not None and utilisation < UNDERLOADED_PCT:
            underloaded.extend(
                {
                    "operator": operator.code,
                    "operation": operation.name,
                    "utilisation_pct": str(v.quantize(utilisation, "0.01")),
                }
                for operator in station
            )
    bottleneck = (
        operations[proposal.bottleneck_index]
        if proposal.bottleneck_index is not None
        else None
    )
    return {
        "method": "greedy_longest_processing_time_skill_constrained",
        "heuristic": True,
        "line": line_code,
        "active_operators": len(roster),
        "assigned_operators": sum(len(station) for station in proposal.assignments),
        "pitch_minutes_before": str(v.quantize(pitch_before, "0.0001")),
        "pitch_minutes_after": (
            str(v.quantize(pitch_after, "0.0001")) if pitch_after is not None else None
        ),
        "pitch_improvement_pct": (
            str(v.quantize((pitch_before - pitch_after) / pitch_before * 100, "0.01"))
            if pitch_after is not None and pitch_before > 0
            else None
        ),
        "balance_efficiency_before_pct": str(
            v.quantize(theoretical_pitch / pitch_before * 100, "0.01")
        )
        if pitch_before > 0
        else None,
        "balance_efficiency_after_pct": (
            str(v.quantize(theoretical_pitch / pitch_after * 100, "0.01"))
            if pitch_after
            else None
        ),
        # Operator efficiency already sits inside the proposed cycle
        # times, so output after is not scaled by efficiency_bp again.
        "hourly_output_after": (
            str(v.quantize(Decimal(60) / pitch_after, "0.01")) if pitch_after else None
        ),
        "shift_output_after": (
            str(v.quantize(Decimal(shift_minutes) / pitch_after, "0.01"))
            if pitch_after
            else None
        ),
        "bottleneck_operation": bottleneck.name if bottleneck else None,
        "bottleneck_cycle_minutes": (
            str(v.quantize(pitch_after, "0.0001")) if pitch_after is not None else None
        ),
        "unstaffed_operations": [operations[index].name for index in proposal.unstaffed],
        "idle_operators": [
            {"operator": operator.code, "grade": operator.grade, "reason": reason}
            for operator, reason in proposal.idle
        ],
        "underloaded_threshold_pct": str(UNDERLOADED_PCT),
        "underloaded_operators": underloaded,
        "rows": rows,
    }


def target_payload(
    operations: Sequence[BalancingOperation],
    *,
    baseline: Sequence[int],
    proposal: AssignmentProposal | None,
    roster: Sequence[BalancingOperator] | None,
    headcount: int,
    shift_minutes: int,
    efficiency: Decimal,
    target_output: int,
) -> Payload:
    """Operators per operation for a target output per shift.

    Required pitch is the shift's productive minutes over the target;
    each operation needs the ceiling of its SMV over that pitch (a
    zero-SMV operation needs nobody). Stated beside the baseline and,
    when a roster was given, the proposed assignment, with a grade
    pool check: cumulative demand at each grade threshold against
    active operators at or above it.
    """
    target = v.positive_int(target_output, "target_output")
    if efficiency == 0:
        refuse("zero_efficiency", "efficiency_bp must be above zero to plan output")
    required_pitch = Decimal(shift_minutes) * efficiency / target
    rows: list[Payload] = []
    needed: list[int] = []
    bottleneck_operation = ""
    bottleneck_cycle = Decimal(0)
    for index, operation in enumerate(operations):
        count = (
            0
            if operation.smv == 0
            else max(
                1,
                int((operation.smv / required_pitch).to_integral_value(rounding=ROUND_CEILING)),
            )
        )
        needed.append(count)
        cycle = operation.smv / count if count else Decimal(0)
        if cycle > bottleneck_cycle:
            bottleneck_cycle = cycle
            bottleneck_operation = operation.name
        rows.append(
            {
                "seq": operation.seq,
                "operation": operation.name,
                "grade": operation.grade,
                "smv_minutes": str(operation.smv),
                "operators_needed": count,
                "baseline_operators": baseline[index],
                "delta_vs_baseline": count - baseline[index],
                "proposed_operators": (
                    len(proposal.assignments[index]) if proposal is not None else None
                ),
                "cycle_at_needed_minutes": str(v.quantize(cycle, "0.0001")),
            }
        )
    total_needed = sum(needed)
    payload: Payload = {
        "target_output_per_shift": target,
        "shift_minutes": shift_minutes,
        "required_pitch_minutes": str(v.quantize(required_pitch, "0.0001")),
        "total_operators_needed": total_needed,
        "headcount": headcount,
        "delta_operators": total_needed - headcount,
        "bottleneck_operation": bottleneck_operation,
        "bottleneck_cycle_minutes": str(v.quantize(bottleneck_cycle, "0.0001")),
        "output_at_needed_per_shift": str(
            v.quantize(Decimal(shift_minutes) * efficiency / bottleneck_cycle, "0.01")
        )
        if bottleneck_cycle > 0
        else None,
        "rows": rows,
    }
    if roster is not None:
        checks: list[Payload] = []
        for grade in ("A", "B", "C", "D"):
            threshold = _rank(grade)
            demand = sum(
                count
                for operation, count in zip(operations, needed, strict=True)
                if _rank(operation.grade) >= threshold
            )
            supply = sum(1 for operator in roster if _rank(operator.grade) >= threshold)
            checks.append(
                {
                    "grade_at_or_above": grade,
                    "operators_needed": demand,
                    "active_operators": supply,
                    "shortfall": max(demand - supply, 0),
                }
            )
        payload["grade_pool_check"] = checks
    return payload
