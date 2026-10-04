"""Line plans: overtime and rebalance plans for sewing lines.

Line balance and skill matrix read the current line; overtime
and rebalance plans state the change -- extra hours to clear
backlog, and operator moves to level station load."""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.domain_balancing import line_balance, style_operations
from stitchledger.domain_grading import allocate_ratio
from stitchledger.errors import refuse
from stitchledger.records import fetch_record
from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_decimal, row_int


def overtime_plan(
    session: Session,
    line_id: int,
    *,
    style_id: object,
    extra_minutes: int,
    efficiency_bp: int = 10000,
) -> Payload:
    """Extra pieces from overtime minutes at the balanced pitch."""
    overtime_line = fetch_record(session, "sewing-line", line_id)
    extra = v.positive_int(extra_minutes, "extra_minutes")
    overtime_style = fetch_record(session, "style", style_id)
    balance = line_balance(
        session,
        row_int(overtime_style, "id"),
        operators=row_int(overtime_line, "operators"),
        shift_minutes=row_int(overtime_line, "shift_minutes"),
        efficiency_bp=efficiency_bp,
    )
    pitch = Decimal(str(balance["pitch_minutes"]))
    efficiency = v.bp_fraction(efficiency_bp, "efficiency_bp")
    extra_pieces = Decimal(extra) / pitch * efficiency if pitch > 0 else Decimal(0)
    operator_minutes = extra * row_int(overtime_line, "operators")
    return {
        "line": overtime_line["code"],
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
    rebalance_style = fetch_record(session, "style", style_id)
    rebalance_line = fetch_record(session, "sewing-line", line_id)
    target = v.positive_int(target_hourly_output, "target_hourly_output")
    efficiency = v.bp_fraction(efficiency_bp, "efficiency_bp")
    if efficiency == 0:
        refuse("zero_efficiency", "efficiency_bp must be above zero to plan output")
    operations = style_operations(session, row_int(rebalance_style, "id"))
    smvs = [row_decimal(row, "smv_minutes") for row in operations]
    total_smv = sum(smvs, Decimal(0))
    if total_smv <= 0:
        refuse("bad_bulletin", "operation SMV total must be positive")
    declared = row_int(rebalance_line, "operators")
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
    verdict = "rebalance_needed" if shortfall else "staffed_for_target"
    return verdict, {
        "style": rebalance_style["code"],
        "line": rebalance_line["code"],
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
