"""Sewing-line balancing, operator skill coverage and overtime capacity.

Balancing allocates a fixed operator count across a style's operations
in proportion to SMV by largest remainder, so assigned operators always
sum to the line headcount. The bottleneck is the operation with the
highest minutes per assigned operator; pitch time is that bottleneck
cycle, and hourly output follows from it exactly.

The named-operator optimisation and target simulation that can ride
alongside the proportional baseline live in
``domain_balancing_optimise``. Stating the work in progress on the
line adds a queueing analysis beside the same baseline: station
capacities and utilisations, the bottleneck, critical WIP, a
throughput forecast and Little's-law flow time. It is a read-only
fluid/CONWIP model, not a stochastic simulation, and writes nothing.
"""

from __future__ import annotations

from collections.abc import Sequence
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


def _q2(value: Decimal) -> str:
    return str(v.quantize(value, "0.01"))


def wip_queueing_payload(
    operations: Sequence[BalancingOperation],
    assigned: Sequence[int],
    *,
    efficiency: Decimal,
    wip_pieces: int,
    release_rate_per_hour: int | None = None,
    horizon_minutes: int = 480,
) -> Payload:
    """WIP bottleneck and queueing analysis over a balanced allocation.

    Deterministic fluid model in exact Decimal. Each manned station's
    capacity is ``60 * efficiency / cycle`` pieces per hour; the
    bottleneck is the least capacity (earliest operation on a tie,
    matching the baseline pitch). Raw process time ``T0`` is total
    SMV over efficiency -- the time a piece is being worked with no
    queueing -- and critical WIP ``W0 = bottleneck_rate * T0`` is the
    least maintained WIP that can keep the bottleneck fed. Below
    ``W0`` the best-case (CONWIP) throughput is ``WIP / T0`` and the
    line is WIP-starved; above it throughput caps at the bottleneck
    rate and the excess WIP queues before the bottleneck. A stated
    release rate caps the forecast further and, above bottleneck
    capacity, is unstable: the backlog before the line grows at
    ``release - forecast`` per hour over the horizon. Without a
    release rate the demand utilisation assumes a saturated feed at
    bottleneck capacity, stated in ``demand_basis``; no backlog is
    then forecast. Flow time follows Little's law ``L = lambda * W``
    at the forecast throughput, floored at ``T0`` because a piece
    cannot leave faster than its work content; the queueing delay is
    the excess over ``T0``. An unmanned operation with work refuses:
    the line then produces nothing, however the rest is balanced.
    """
    wip = v.nonnegative_int(wip_pieces, "wip_pieces")
    horizon = v.positive_int(horizon_minutes, "queue_horizon_minutes")
    release = (
        v.positive_int(release_rate_per_hour, "release_rate_per_hour")
        if release_rate_per_hour is not None
        else None
    )
    if efficiency == 0:
        refuse("zero_efficiency", "efficiency_bp must be above zero to analyse queueing")
    if efficiency < 0 or efficiency > 1:
        refuse("bad_efficiency", "efficiency must be a fraction within 0..1")
    if len(operations) != len(assigned):
        refuse("bad_balance", "assigned operators do not match the operation bulletin")
    unmanned = [
        operation.name
        for operation, count in zip(operations, assigned, strict=True)
        if operation.smv > 0 and count == 0
    ]
    if unmanned:
        refuse(
            "unmanned_operation",
            "queueing analysis needs every operation manned; the line produces "
            "nothing while an operation has no operator",
            operations=unmanned,
        )
    if any(operation.smv < 0 for operation in operations) or any(
        count < 0 for count in assigned
    ):
        refuse("bad_bulletin", "operation SMV and assigned operators must not be negative")
    total_smv = sum((operation.smv for operation in operations), Decimal(0))
    if total_smv <= 0:
        refuse("bad_bulletin", "operation SMV total must be positive")
    cycles = [
        operation.smv / count if count else Decimal(0)
        for operation, count in zip(operations, assigned, strict=True)
    ]
    capacities: list[Decimal | None] = [
        Decimal(60) * efficiency / cycle if cycle > 0 else None for cycle in cycles
    ]
    bottleneck_index = min(
        (index for index, capacity in enumerate(capacities) if capacity is not None),
        key=lambda index: (capacities[index], operations[index].seq),
    )
    bottleneck_capacity = capacities[bottleneck_index]
    assert bottleneck_capacity is not None  # chosen among manned stations above
    demand = Decimal(release) if release is not None else bottleneck_capacity
    raw_process = total_smv / efficiency
    critical_wip = bottleneck_capacity * raw_process / Decimal(60)
    wip_only_rate = Decimal(wip * 60) / raw_process
    wip_limited_rate = min(wip_only_rate, bottleneck_capacity)
    forecast = min(wip_limited_rate, demand) if release is not None else wip_limited_rate
    limiting = [
        name
        for name, rate in (
            ("wip", wip_only_rate),
            ("bottleneck", bottleneck_capacity),
            ("release", Decimal(release) if release is not None else None),
        )
        if rate is not None and rate == forecast
    ]
    little_flow = Decimal(wip * 60) / forecast if forecast > 0 else None
    flow = max(raw_process, little_flow) if little_flow is not None else raw_process
    excess_wip = max(Decimal(wip) - critical_wip, Decimal(0))
    growth = (
        max(Decimal(release) - forecast, Decimal(0)) if release is not None else None
    )
    if release is not None and Decimal(release) > bottleneck_capacity:
        regime = "unstable_release_exceeds_bottleneck"
    elif Decimal(wip) < critical_wip:
        regime = "wip_starved"
    elif Decimal(wip) > critical_wip:
        regime = "wip_excess"
    else:
        regime = "critical_wip"
    rows: list[Payload] = []
    for index, (operation, count, cycle, capacity) in enumerate(
        zip(operations, assigned, cycles, capacities, strict=True)
    ):
        rows.append(
            {
                "seq": operation.seq,
                "operation": operation.name,
                "operators": count,
                "cycle_minutes": str(v.quantize(cycle, "0.0001")),
                "capacity_per_hour": _q2(capacity) if capacity is not None else None,
                "demand_utilisation_pct": _q2(demand / capacity * 100)
                if capacity is not None
                else "0.00",
                "forecast_utilisation_pct": _q2(forecast / capacity * 100)
                if capacity is not None
                else "0.00",
                "is_bottleneck": index == bottleneck_index,
            }
        )
    return {
        "model": "fluid_conwip_littles_law",
        "regime": regime,
        "wip_pieces": wip,
        "release_rate_per_hour": release,
        "demand_basis": "release_rate" if release is not None else "saturated_feed",
        "demand_rate_per_hour": _q2(demand),
        "horizon_minutes": horizon,
        "bottleneck_operation": operations[bottleneck_index].name,
        "bottleneck_seq": operations[bottleneck_index].seq,
        "bottleneck_capacity_per_hour": _q2(bottleneck_capacity),
        "raw_process_minutes": _q2(raw_process),
        "critical_wip_pieces": _q2(critical_wip),
        "wip_shortfall_to_critical_pieces": _q2(
            max(critical_wip - Decimal(wip), Decimal(0))
        ),
        "excess_wip_over_critical_pieces": _q2(excess_wip),
        "bottleneck_queue_pieces": _q2(excess_wip),
        "bottleneck_wait_minutes": _q2(excess_wip * 60 / bottleneck_capacity),
        "wip_limited_throughput_per_hour": _q2(wip_limited_rate),
        "forecast_throughput_per_hour": _q2(forecast),
        "forecast_pieces_in_horizon": _q2(forecast * horizon / Decimal(60)),
        "limiting_factors": limiting,
        "little_flow_time_minutes": _q2(little_flow) if little_flow is not None else None,
        "flow_time_minutes": _q2(flow),
        "queueing_delay_minutes": _q2(flow - raw_process),
        "implied_wip_pieces": _q2(forecast * flow / Decimal(60)),
        "backlog_growth_per_hour": _q2(growth) if growth is not None else None,
        "backlog_after_horizon_pieces": _q2(growth * horizon / Decimal(60))
        if growth is not None
        else None,
        "rows": rows,
    }


def line_balance(session: Session, style_id: int, *,
    operators: int | None = None,
    shift_minutes: int = 480,
    efficiency_bp: int = 10000,
    line_id: str | None = None,
    target_output: int | None = None,
    wip_pieces: int | None = None,
    release_rate_per_hour: int | None = None,
    queue_horizon_minutes: int | None = None) -> Payload:
    """Allocate operators across operations and derive pitch/output.

    With ``line_id`` the active roster supplies the headcount and a
    skill-constrained assignment is proposed beside the proportional
    baseline; a stated ``operators`` that disagrees with the roster
    refuses rather than silently balancing a different crew. With
    ``target_output`` (pieces per shift) the operators each operation
    needs at that output are simulated. With ``wip_pieces`` a WIP
    bottleneck/queueing analysis over the baseline allocation rides
    alongside (see ``wip_queueing_payload``), optionally capped by
    ``release_rate_per_hour`` over ``queue_horizon_minutes`` (default
    the shift). None of the modes writes anything.
    """
    if wip_pieces is None and (
        release_rate_per_hour is not None or queue_horizon_minutes is not None
    ):
        fail(
            "wip_required",
            "state --wip-pieces for queueing analysis; release rate and "
            "horizon only qualify it",
        )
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
    if wip_pieces is not None:
        result["queueing"] = wip_queueing_payload(
            balancing_operations,
            assigned,
            efficiency=efficiency,
            wip_pieces=wip_pieces,
            release_rate_per_hour=release_rate_per_hour,
            horizon_minutes=queue_horizon_minutes
            if queue_horizon_minutes is not None
            else minutes,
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
