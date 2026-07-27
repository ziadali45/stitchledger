"""Sewing-line balancing, operator skill coverage and overtime capacity.

Balancing allocates a fixed operator count across a style's operations
in proportion to SMV by largest remainder, so assigned operators always
sum to the line headcount. The bottleneck is the operation with the
highest minutes per assigned operator; pitch time is that bottleneck
cycle, and hourly output follows from it exactly.

Given a line, the balance also proposes a named-operator assignment:
a greedy longest-processing-time heuristic under the skill constraint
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
from stitchledger.domain_grading import allocate_ratio
from stitchledger.errors import fail, refuse
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal, row_int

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


def style_operations(session: Session, style_id: int) -> list[Payload]:
    _operations_rows = session.fetchall(
        "SELECT seq, name, machine, smv_minutes, grade FROM operations"
        " WHERE style_id = ? ORDER BY seq",
        (style_id,),
    )
    if not _operations_rows:
        refuse("no_operations", "style has no operation bulletin to balance")
    return _operations_rows


def line_balance(session: Session, style_id: int, *,
    operators: int | None = None,
    shift_minutes: int = 480,
    efficiency_bp: int = 10000,
    line_id: str | None = None,
    target_output: int | None = None) -> Payload:
    """Allocate operators across operations and derive pitch/output.

    With ``line_id`` the active roster supplies the headcount and a
    skill-constrained assignment is proposed beside the proportional
    baseline; a stated ``operators`` that disagrees with the roster
    refuses rather than silently balancing a different crew. With
    ``target_output`` (pieces per shift) the operators each operation
    needs at that output are simulated. Neither writes anything.
    """
    balance_style = fetch_record(session, "style", style_id)
    minutes = v.positive_int(shift_minutes, "shift_minutes")
    efficiency = v.bp_fraction(efficiency_bp, "efficiency_bp")
    operations = style_operations(session, style_id)
    roster: list[BalancingOperator] | None = None
    line_code: object = None
    if line_id is not None:
        balance_line = fetch_record(session, "sewing-line", line_id)
        line_code = balance_line["code"]
        roster = [
            BalancingOperator(
                code=str(row["operator_code"]),
                grade=str(row["skill_grade"]),
                efficiency=v.bp_fraction(row["efficiency_bp"], "efficiency_bp"),
            )
            for row in session.fetchall(
                "SELECT operator_code, skill_grade, efficiency_bp FROM line_operators"
                " WHERE line_id = ? AND status = 'active' ORDER BY operator_code",
                (row_int(balance_line, "id"),),
            )
        ]
        if not roster:
            refuse("no_active_operators", "line has no active operators to assign")
        if operators is not None and v.positive_int(operators, "operators") != len(roster):
            refuse(
                "operator_count_mismatch",
                "operators disagrees with the line's active roster",
                operators=operators,
                active_operators=len(roster),
            )
        headcount = len(roster)
    elif operators is None:
        fail("operators_required", "state --operators or --line-id for the roster")
    else:
        headcount = v.positive_int(operators, "operators")
    smvs = [row_decimal(row, "smv_minutes") for row in operations]
    total_smv = sum(smvs, Decimal(0))
    if total_smv <= 0:
        refuse("bad_bulletin", "operation SMV total must be positive")
    weights = [int(smv * 10000) for smv in smvs]
    assigned = allocate_ratio(headcount, weights)
    line_balance_rows: list[Payload] = []
    bottleneck: dict[str, object] | None = None
    for row, smv, line_balance_count in zip(operations, smvs, assigned, strict=True):
        cycle = smv / line_balance_count if line_balance_count else Decimal(0)
        line_balance_entry = { "seq": row["seq"],
            "operation": row["name"],
            "machine": row["machine"],
            "grade": row["grade"],
            "smv_minutes": str(smv),
            "operators": line_balance_count,
            "cycle_minutes": str(v.quantize(cycle, "0.0001")),
            "unmanned": line_balance_count == 0,
        }
        line_balance_rows.append(line_balance_entry)
        if line_balance_count and (
            bottleneck is None or cycle > Decimal(str(bottleneck["_cycle"])) ):
            bottleneck = {**line_balance_entry, "_cycle": cycle}
    if bottleneck is None:
        refuse("bad_balance", "no operation received an operator")
    pitch = bottleneck["_cycle"]
    if not isinstance(pitch, Decimal):  # built above from Decimal cycle times
        refuse("bad_balance", "bottleneck cycle is malformed")
    hourly = Decimal(60) / pitch * efficiency if pitch > 0 else Decimal(0)
    daily = hourly * Decimal(minutes) / Decimal(60)
    theoretical_pitch = total_smv / headcount
    balance_efficiency = theoretical_pitch / pitch if pitch > 0 else Decimal(0)
    bottleneck.pop("_cycle")
    result: Payload = {"style": balance_style["code"], "operators": headcount,
        "total_smv": str(total_smv),
        "pitch_minutes": str(v.quantize(pitch, "0.0001")),
        "theoretical_pitch_minutes": str(v.quantize(theoretical_pitch, "0.0001")),
        "balance_efficiency_pct": str(v.quantize(balance_efficiency * 100, "0.01")),
        "hourly_output": str(v.quantize(hourly, "0.01")),
        "daily_output": str(v.quantize(daily, "0.01")),
        "bottleneck": bottleneck,
        "unmanned_operations": [row["operation"] for row in line_balance_rows if row["unmanned"]],
        "rows": line_balance_rows,
    }
    balancing_operations = [
        BalancingOperation(
            seq=row_int(row, "seq"), name=str(row["name"]), grade=str(row["grade"]), smv=smv
        )
        for row, smv in zip(operations, smvs, strict=True)
    ]
    proposal: AssignmentProposal | None = None
    if roster is not None:
        proposal = propose_assignment(balancing_operations, roster)
        result["optimisation"] = _optimisation_payload(
            balancing_operations,
            roster,
            proposal,
            line_code=line_code,
            pitch_before=pitch,
            theoretical_pitch=theoretical_pitch,
            shift_minutes=minutes,
        )
    if target_output is not None:
        result["target_simulation"] = _target_payload(
            balancing_operations,
            baseline=assigned,
            proposal=proposal,
            roster=roster,
            headcount=headcount,
            shift_minutes=minutes,
            efficiency=efficiency,
            target_output=target_output,
        )
    return result


def _optimisation_payload(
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


def _target_payload(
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


def skill_matrix(session: Session, line_id: int) -> Payload:
    """Operator headcount and average efficiency by skill grade."""
    matrix_line = fetch_record(session, "sewing-line", line_id)
    # Declared SQL aggregates per grade; dec_avg rounds the exact
    # mean half-up, where float division plus round() banked halves.
    skill_matrix_rows = session.fetchall(
        "SELECT skill_grade, COUNT(*) AS operators,"
        " SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active,"
        " dec_avg(CASE WHEN status = 'active' THEN efficiency_bp END, 0)"
        " AS avg_efficiency_bp FROM line_operators WHERE line_id = ?"
        " GROUP BY skill_grade",
        (line_id,),
    )
    by_grade = {str(row["skill_grade"]): row for row in skill_matrix_rows}
    grades: dict[str, dict[str, object]] = {}
    for grade in ("A", "B", "C", "D"):
        row = by_grade.get(grade, {})
        grades[grade] = {
            "operators": row_int(row, "operators") if row else 0,
            "active": row_int(row, "active") if row else 0,
            "avg_efficiency_bp": int(str(row.get("avg_efficiency_bp") or 0)),
        }
    return {"line": matrix_line["code"], "declared_operators": matrix_line["operators"],
        "registered": sum(row_int(row, "operators") for row in skill_matrix_rows),
        "active": sum(row_int(row, "active") for row in skill_matrix_rows),
        "grades": grades,
    }


def skill_gaps(session: Session, line_id: int, *, style_id: object) -> BoardResult:
    """Can the line staff the style's graded operations?

    Operations are staffed hardest-first: an A operation needs an A
    operator, a B operation accepts A or B, and so on. The greedy match
    is exact for this nested grade structure; leftover unstaffed
    operations are the hiring/training gap.
    """
    gaps_line = fetch_record(session, "sewing-line", line_id)
    gaps_style = fetch_record(session, "style", style_id)
    operations = style_operations(session, row_int(gaps_style, "id"))
    skill_gaps_operators = session.fetchall(
        "SELECT operator_code, skill_grade FROM line_operators"
        " WHERE line_id = ? AND status = 'active' ORDER BY operator_code",
        (line_id,),
    )
    available = sorted(skill_gaps_operators, key=lambda r: -GRADE_RANK[str(r["skill_grade"])])
    needed = sorted(operations, key=lambda r: -GRADE_RANK[str(r["grade"])])
    assignments: list[Payload] = []
    gaps: list[Payload] = []
    pool = list(available)
    for operation in needed:
        rank = GRADE_RANK[str(operation["grade"])]
        # Lowest sufficient grade first, so scarce A operators stay free
        # for A operations later in the bulletin.
        sufficient = [op for op in pool if GRADE_RANK[str(op["skill_grade"])] >= rank]
        match = min(sufficient, key=lambda op: GRADE_RANK[str(op["skill_grade"])], default=None)
        if match is None:
            gaps.append(
                {
                    "seq": operation["seq"],
                    "operation": operation["name"],
                    "grade": operation["grade"],
                }
            )
        else:
            pool.remove(match)
            assignments.append(
                {
                    "seq": operation["seq"],
                    "operation": operation["name"],
                    "grade": operation["grade"],
                    "operator": match["operator_code"],
                    "operator_grade": match["skill_grade"],
                }
            )
    assignments.sort(key=lambda row: int(str(row["seq"])))
    return ("staffed" if not gaps else "gap"), { "line": gaps_line["code"],
        "style": gaps_style["code"],
        "operations": len(operations),
        "active_operators": len(skill_gaps_operators),
        "staffed": len(assignments),
        "assignments": assignments,
        "gaps": gaps,
        "spare_operators": [op["operator_code"] for op in pool],
    }
