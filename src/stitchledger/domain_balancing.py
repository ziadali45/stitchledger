"""Sewing-line balancing, operator skill coverage and overtime capacity.

Balancing allocates a fixed operator count across a style's operations
in proportion to SMV by largest remainder, so assigned operators always
sum to the line headcount. The bottleneck is the operation with the
highest minutes per assigned operator; pitch time is that bottleneck
cycle, and hourly output follows from it exactly.
"""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.domain_grading import allocate_ratio
from stitchledger.errors import refused
from stitchledger.records import get_record
from stitchledger.render import BoardResult, Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_decimal, row_int

GRADE_RANK = {"A": 4, "B": 3, "C": 2, "D": 1}


def _operations(session: Session, style_id: int) -> list[Payload]:
    _operations_rows = session.fetchall(
        "SELECT seq, name, machine, smv_minutes, grade FROM operations"
        " WHERE style_id = ? ORDER BY seq",
        (style_id,),
    )
    if not _operations_rows:
        raise refused("no_operations", "style has no operation bulletin to balance")
    return _operations_rows


def line_balance(
    session: Session,
    style_id: int,
    *,
    operators: int,
    shift_minutes: int = 480,
    efficiency_bp: int = 10000,
) -> Payload:
    """Allocate operators across operations and derive pitch/output."""
    style = get_record(session, entity("style"), style_id)
    headcount = v.positive_int(operators, "operators")
    minutes = v.positive_int(shift_minutes, "shift_minutes")
    efficiency = Decimal(v.bp_range(efficiency_bp, "efficiency_bp")) / Decimal(10000)
    operations = _operations(session, style_id)
    smvs = [row_decimal(row, "smv_minutes") for row in operations]
    total_smv = sum(smvs, Decimal(0))
    if total_smv <= 0:
        raise refused("bad_bulletin", "operation SMV total must be positive")
    weights = [int(smv * 10000) for smv in smvs]
    assigned = allocate_ratio(headcount, weights)
    line_balance_rows: list[Payload] = []
    bottleneck: dict[str, object] | None = None
    for row, smv, line_balance_count in zip(operations, smvs, assigned, strict=True):
        cycle = smv / line_balance_count if line_balance_count else Decimal(0)
        line_balance_entry = {
            "seq": row["seq"],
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
            bottleneck is None or cycle > Decimal(str(bottleneck["_cycle"]))
        ):
            bottleneck = {**line_balance_entry, "_cycle": cycle}
    if bottleneck is None:
        raise refused("bad_balance", "no operation received an operator")
    pitch = bottleneck["_cycle"]
    if not isinstance(pitch, Decimal):  # built above from Decimal cycle times
        raise refused("bad_balance", "bottleneck cycle is malformed")
    hourly = Decimal(60) / pitch * efficiency if pitch > 0 else Decimal(0)
    daily = hourly * Decimal(minutes) / Decimal(60)
    theoretical_pitch = total_smv / headcount
    balance_efficiency = theoretical_pitch / pitch if pitch > 0 else Decimal(0)
    bottleneck.pop("_cycle")
    return {
        "style": style["code"],
        "operators": headcount,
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


def skill_matrix(session: Session, line_id: int) -> Payload:
    """Operator headcount and average efficiency by skill grade."""
    line = get_record(session, entity("sewing-line"), line_id)
    skill_matrix_rows = session.fetchall(
        "SELECT skill_grade, efficiency_bp, status FROM line_operators WHERE line_id = ?",
        (line_id,),
    )
    grades: dict[str, dict[str, object]] = {}
    for grade in ("A", "B", "C", "D"):
        members = [r for r in skill_matrix_rows if r["skill_grade"] == grade]
        active = [r for r in members if r["status"] == "active"]
        avg = sum(row_int(r, "efficiency_bp") for r in active) / len(active) if active else 0
        grades[grade] = {
            "operators": len(members),
            "active": len(active),
            "avg_efficiency_bp": round(avg),
        }
    return {
        "line": line["code"],
        "declared_operators": line["operators"],
        "registered": len(skill_matrix_rows),
        "active": sum(1 for r in skill_matrix_rows if r["status"] == "active"),
        "grades": grades,
    }


def skill_gaps(session: Session, line_id: int, *, style_id: object) -> BoardResult:
    """Can the line staff the style's graded operations?

    Operations are staffed hardest-first: an A operation needs an A
    operator, a B operation accepts A or B, and so on. The greedy match
    is exact for this nested grade structure; leftover unstaffed
    operations are the hiring/training gap.
    """
    line = get_record(session, entity("sewing-line"), line_id)
    style = get_record(session, entity("style"), style_id)
    operations = _operations(session, row_int(style, "id"))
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
    return ("staffed" if not gaps else "gap"), {
        "line": line["code"],
        "style": style["code"],
        "operations": len(operations),
        "active_operators": len(skill_gaps_operators),
        "staffed": len(assignments),
        "assignments": assignments,
        "gaps": gaps,
        "spare_operators": [op["operator_code"] for op in pool],
    }


def overtime_plan(
    session: Session,
    line_id: int,
    *,
    style_id: object,
    extra_minutes: int,
    efficiency_bp: int = 10000,
) -> Payload:
    """Extra pieces from overtime minutes at the balanced pitch."""
    line = get_record(session, entity("sewing-line"), line_id)
    extra = v.positive_int(extra_minutes, "extra_minutes")
    style = get_record(session, entity("style"), style_id)
    balance = line_balance(
        session,
        row_int(style, "id"),
        operators=row_int(line, "operators"),
        shift_minutes=row_int(line, "shift_minutes"),
        efficiency_bp=efficiency_bp,
    )
    pitch = Decimal(str(balance["pitch_minutes"]))
    efficiency = Decimal(v.bp_range(efficiency_bp, "efficiency_bp")) / Decimal(10000)
    extra_pieces = Decimal(extra) / pitch * efficiency if pitch > 0 else Decimal(0)
    operator_minutes = extra * row_int(line, "operators")
    return {
        "line": line["code"],
        "style": balance["style"],
        "extra_minutes": extra,
        "operator_minutes": operator_minutes,
        "pitch_minutes": balance["pitch_minutes"],
        "extra_pieces": str(v.quantize(extra_pieces, "0.01")),
        "daily_output_with_overtime": str(
            v.quantize(Decimal(str(balance["daily_output"])) + extra_pieces, "0.01")
        ),
    }


def line_rebalance_plan(
    session: Session,
    style_id: int,
    *,
    line_id: object,
    target_hourly_output: int,
    efficiency_bp: int = 8000,
) -> BoardResult:
    """Operators per operation to hit a target hourly output.

    Line balance allocates the crew the line has; this plan starts
    from the output the order needs. Required pitch follows from
    target output at stated efficiency, each operation needs the
    ceiling of its SMV over that pitch, and the shortfall against
    declared line operators is the rebalance decision: move people,
    add a shift, or renegotiate the date. Current allocation at
    declared headcount is stated beside required so the moves are
    named per operation, not just totalled.
    """
    style = get_record(session, entity("style"), style_id)
    line = get_record(session, entity("sewing-line"), line_id)
    target = v.positive_int(target_hourly_output, "target_hourly_output")
    efficiency = Decimal(v.bp_range(efficiency_bp, "efficiency_bp")) / Decimal(10000)
    if efficiency == 0:
        raise refused("zero_efficiency", "efficiency_bp must be above zero to plan output")
    operations = _operations(session, row_int(style, "id"))
    smvs = [row_decimal(row, "smv_minutes") for row in operations]
    total_smv = sum(smvs, Decimal(0))
    if total_smv <= 0:
        raise refused("bad_bulletin", "operation SMV total must be positive")
    declared = row_int(line, "operators")
    weights = [int(smv * 10000) for smv in smvs]
    current = allocate_ratio(declared, weights)
    required_pitch = Decimal(60) * efficiency / target
    rows: list[Payload] = []
    total_required = 0
    bottleneck_operation = ""
    bottleneck_cycle = Decimal(0)
    for row, smv, current_count in zip(operations, smvs, current, strict=True):
        required = int((smv / required_pitch).to_integral_value(rounding=ROUND_CEILING))
        required = max(required, 1)
        total_required += required
        cycle = smv / required
        if cycle > bottleneck_cycle:
            bottleneck_cycle = cycle
            bottleneck_operation = str(row["name"])
        rows.append(
            {
                "seq": row["seq"],
                "operation": row["name"],
                "machine": row["machine"],
                "grade": row["grade"],
                "smv_minutes": str(smv),
                "current_operators": current_count,
                "required_operators": required,
                "delta_operators": required - current_count,
                "cycle_at_required_minutes": str(v.quantize(cycle, "0.0001")),
            }
        )
    current_pitch = max(
        (smv / count for smv, count in zip(smvs, current, strict=True) if count), default=Decimal(0)
    )
    current_output = Decimal(60) / current_pitch * efficiency if current_pitch else Decimal(0)
    shortfall = max(total_required - declared, 0)
    return ("rebalance_needed" if shortfall else "staffed_for_target"), {
        "style": style["code"],
        "line": line["code"],
        "target_hourly_output": target,
        "efficiency_bp": efficiency_bp,
        "total_smv": str(total_smv),
        "required_pitch_minutes": str(v.quantize(required_pitch, "0.0001")),
        "current_hourly_output": str(v.quantize(current_output, "0.01")),
        "declared_operators": declared,
        "total_required_operators": total_required,
        "shortfall_operators": shortfall,
        "surplus_operators": max(declared - total_required, 0),
        "bottleneck_operation": bottleneck_operation,
        "bottleneck_cycle_minutes": str(v.quantize(bottleneck_cycle, "0.0001")),
        "rows": rows,
    }
