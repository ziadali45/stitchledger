"""Operations-model arithmetic: flow time, ramp-up, pressing, balancing.

Line output is set by the slowest stage and by how fast a new style
ramps, not by summed operation minutes. These calculators state the
stage model explicitly so industrial engineering can replace the
assumption with time-study values.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    ceil,
    decimal_list,
    grouped,
    paired_lengths,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("production")


@C("stage_minutes:t stations:t bundles:i")
def bundle_flow_time(values: Values) -> dict[str, object]:
    """Bundle flow time and line throughput from stage times and stations.

    Each stage's effective cycle is its bundle minutes divided by
    parallel stations; the slowest effective cycle paces the line.
    Flow time for the last bundle adds first-bundle lead time to
    bottleneck-paced completion of the rest.
    """
    stage_minutes = decimal_list(values, "stage_minutes")
    station_counts = decimal_list(values, "stations")
    stages = paired_lengths(stage_minutes, station_counts, "stage_minutes/stations")
    if any(minutes <= 0 for minutes in stage_minutes) or any(
        count <= 0 or count != count.to_integral_value() for count in station_counts
    ):
        raise unusable("out_of_range", "stage minutes and station counts must be positive")
    bundle_count = positive_int(values, "bundles")
    effective_cycles = [stage_minutes[slot] / station_counts[slot] for slot in range(stages)]
    bottleneck_cycle = max(effective_cycles)
    bottleneck_stage = effective_cycles.index(bottleneck_cycle)
    first_bundle_minutes = sum(stage_minutes, Decimal(0))
    makespan = first_bundle_minutes + bottleneck_cycle * (bundle_count - 1)
    return {
        "stages": stages,
        "bundles": bundle_count,
        "bottleneck_stage_index": bottleneck_stage,
        "bottleneck_cycle_minutes": v.quantize(bottleneck_cycle, "0.0001"),
        "first_bundle_minutes": v.quantize(first_bundle_minutes),
        "makespan_minutes": v.quantize(makespan),
        "throughput_bundles_per_hour": v.quantize(Decimal(60) / bottleneck_cycle),
        "verdict": "stage_imbalanced"
        if bottleneck_cycle > sum(effective_cycles, Decimal(0)) / stages * Decimal("1.5")
        else "flow_balanced",
    }


@C("target_daily_pieces:i start_efficiency_bp:bp daily_gain_bp:bp days:i")
def sewing_line_ramp_plan(values: Values) -> dict[str, object]:
    """Cumulative output while a line ramps efficiency toward target.

    Efficiency gains compound daily until the target rate; pieces
    lost against steady target output price the style changeover.
    The day target efficiency is reached is named so planning does
    not promise full output from the first morning.
    """
    target_pieces = Decimal(positive_int(values, "target_daily_pieces"))
    start_efficiency = bp_frac(values, "start_efficiency_bp")
    daily_gain = bp_frac(values, "daily_gain_bp")
    ramp_days = positive_int(values, "days")
    if start_efficiency <= 0 or start_efficiency > 1:
        raise unusable("out_of_range", "start_efficiency_bp must be inside 1..10000")
    cumulative_pieces = Decimal(0)
    efficiency = start_efficiency
    target_day = 0
    for day in range(1, ramp_days + 1):
        cumulative_pieces += target_pieces * efficiency
        if efficiency >= 1 and not target_day:
            target_day = day
        efficiency = min(efficiency * (1 + daily_gain), Decimal(1))
    steady_pieces = target_pieces * ramp_days
    return {
        "days": ramp_days,
        "cumulative_pieces": ceil(cumulative_pieces),
        "steady_target_pieces": ceil(steady_pieces),
        "ramp_loss_pieces": ceil(steady_pieces - cumulative_pieces),
        "average_efficiency_pct": pct(cumulative_pieces, steady_pieces),
        "final_efficiency_pct": pct(
            min(start_efficiency * (1 + daily_gain) ** (ramp_days - 1), Decimal(1)), Decimal(1)
        ),
        "target_reached_day": target_day,
        "verdict": "ramp_complete" if target_day else "still_ramping",
    }


@C("pieces:i cycle_seconds stations:i efficiency_bp:bp shift_minutes=480")
def press_capacity_plan(values: Values) -> dict[str, object]:
    """Pressing stations and shifts needed for a finishing quantity.

    Press cycle time per piece divided across stations at stated
    efficiency gives hourly throughput; shifts round up because a
    part shift still crews the pressing table. Utilisation of the
    final shift shows whether overtime or another station is due.
    """
    piece_count = positive_int(values, "pieces")
    cycle_seconds = positive(values, "cycle_seconds")
    station_count = positive_int(values, "stations")
    efficiency = bp_frac(values, "efficiency_bp")
    if efficiency <= 0:
        raise unusable("out_of_range", "efficiency_bp must be positive")
    shift_minutes = positive(values, "shift_minutes")
    pieces_per_hour = Decimal(station_count) * Decimal(3600) / cycle_seconds * efficiency
    required_hours = Decimal(piece_count) / pieces_per_hour
    shift_hours = shift_minutes / 60
    shifts = ceil(required_hours / shift_hours)
    capacity_pieces = pieces_per_hour * shift_hours * shifts
    return {
        "pieces": piece_count,
        "stations": station_count,
        "pieces_per_hour": v.quantize(pieces_per_hour),
        "required_hours": v.quantize(required_hours, "0.0001"),
        "shifts": shifts,
        "capacity_pieces": ceil(capacity_pieces),
        "shift_utilisation_pct": pct(Decimal(piece_count), capacity_pieces),
        "verdict": "press_overtime" if shifts > 1 else "press_within_shift",
    }


@C("operation_minutes:t operators:t target_pitch_minutes")
def finishing_line_balance(values: Values) -> dict[str, object]:
    """Finishing operation load against target pitch, station by station.

    Each operation's effective pitch is minutes per piece divided
    by its operators; operations above target pitch starve the
    packing table. Total operator-minutes per piece states the
    labour content the balance must staff.
    """
    operation_minutes = decimal_list(values, "operation_minutes")
    operator_counts = decimal_list(values, "operators")
    operations = paired_lengths(operation_minutes, operator_counts, "operation_minutes/operators")
    if any(minutes <= 0 for minutes in operation_minutes) or any(
        count <= 0 or count != count.to_integral_value() for count in operator_counts
    ):
        raise unusable("out_of_range", "operation minutes and operators must be positive")
    target_pitch = positive(values, "target_pitch_minutes")
    effective_pitches = [
        operation_minutes[slot] / operator_counts[slot] for slot in range(operations)
    ]
    overloaded = [slot for slot, pitch in enumerate(effective_pitches) if pitch > target_pitch]
    bottleneck_pitch = max(effective_pitches)
    return {
        "operations": operations,
        "total_operators": ceil(sum(operator_counts, Decimal(0))),
        "labour_minutes_per_piece": v.quantize(sum(operation_minutes, Decimal(0)), "0.0001"),
        "bottleneck_operation_index": effective_pitches.index(bottleneck_pitch),
        "bottleneck_pitch_minutes": v.quantize(bottleneck_pitch, "0.0001"),
        "overloaded_operations": ",".join(str(slot) for slot in overloaded),
        "pieces_per_hour_at_bottleneck": v.quantize(Decimal(60) / bottleneck_pitch),
        "verdict": "finishing_overloaded" if overloaded else "finishing_balanced",
    }


OPERATIONS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
