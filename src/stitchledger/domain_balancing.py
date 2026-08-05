"""Sewing-line balancing, operator skill coverage and overtime capacity.

Balancing allocates a fixed operator count across a style's operations
in proportion to SMV by largest remainder, so assigned operators always
sum to the line headcount. The bottleneck is the operation with the
highest minutes per assigned operator; pitch time is that bottleneck
cycle, and hourly output follows from it exactly.

The named-operator optimisation and target simulation that can ride
alongside the proportional baseline live in
``domain_balancing_optimise``.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_balancing_optimise import (
    GRADE_RANK,
    AssignmentProposal,
    BalancingOperation,
    BalancingOperator,
    optimisation_payload,
    propose_assignment,
    target_payload,
)
from stitchledger.domain_grading import allocate_ratio
from stitchledger.errors import fail, refuse
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal, row_int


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
        result["optimisation"] = optimisation_payload(
            balancing_operations,
            roster,
            proposal,
            line_code=line_code,
            pitch_before=pitch,
            theoretical_pitch=theoretical_pitch,
            shift_minutes=minutes,
        )
    if target_output is not None:
        result["target_simulation"] = target_payload(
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
