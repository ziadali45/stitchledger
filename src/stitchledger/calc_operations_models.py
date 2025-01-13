"""Operations-model arithmetic: flow time, ramp-up, pressing, balancing.

Line output is set by the slowest stage and by how fast a new style
ramps, not by summed operation minutes. These calculators state the
stage model explicitly so industrial engineering can replace the
assumption with time-study values.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, paired_lengths, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("production")


@C("stage_minutes:t stations:t bundles:i")
def bundle_flow_time(values: Values) -> dict[str, object]:
    """Bundle flow time and line throughput from stage times and stations.

    Each stage's effective cycle is its bundle minutes divided by
    parallel stations; the slowest effective cycle paces the line.
    Flow time for the last bundle adds first-bundle lead time to
    bottleneck-paced completion of the rest.
    """
    stage_minutes = values.decimal_list("stage_minutes")
    station_counts = values.decimal_list("stations")
    stages = paired_lengths(stage_minutes, station_counts, "stage_minutes/stations")
    if any(minutes <= 0 for minutes in stage_minutes) or any(
        count <= 0 or count != count.to_integral_value() for count in station_counts
    ):
        raise unusable("out_of_range", "stage minutes and station counts must be positive")
    bundle_count = values.positive_int("bundles")
    effective_cycles = [stage_minutes[slot] / station_counts[slot] for slot in range(stages)]
    bottleneck_cycle = max(effective_cycles)
    bottleneck_stage = effective_cycles.index(bottleneck_cycle)
    first_bundle_minutes = sum(stage_minutes, Decimal(0))
    makespan = first_bundle_minutes + bottleneck_cycle * (bundle_count - 1)
    return verdict_payload(
        "stage_imbalanced"
        if bottleneck_cycle > sum(effective_cycles, Decimal(0)) / stages * Decimal("1.5")
        else "flow_balanced",
        stages=stages,
        bundles=bundle_count,
        bottleneck_stage_index=bottleneck_stage,
        bottleneck_cycle_minutes=v.quantize(bottleneck_cycle, "0.0001"),
        first_bundle_minutes=v.quantize(first_bundle_minutes),
        makespan_minutes=v.quantize(makespan),
        throughput_bundles_per_hour=v.quantize(Decimal(60) / bottleneck_cycle),
    )


@C("target_daily_pieces:i start_efficiency_bp:bp daily_gain_bp:bp days:i")
def sewing_line_ramp_plan(values: Values) -> dict[str, object]:
    """Cumulative output while a line ramps efficiency toward target.

    Efficiency gains compound daily until the target rate; pieces
    lost against steady target output price the style changeover.
    The day target efficiency is reached is named so planning does
    not promise full output from the first morning.
    """
    target_pieces = Decimal(values.positive_int("target_daily_pieces"))
    start_efficiency = values.bp_frac("start_efficiency_bp")
    daily_gain = values.bp_frac("daily_gain_bp")
    ramp_days = values.positive_int("days")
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
    return verdict_payload(
        "ramp_complete" if target_day else "still_ramping",
        days=ramp_days,
        cumulative_pieces=ceil(cumulative_pieces),
        steady_target_pieces=ceil(steady_pieces),
        ramp_loss_pieces=ceil(steady_pieces - cumulative_pieces),
        average_efficiency_pct=pct(cumulative_pieces, steady_pieces),
        final_efficiency_pct=pct(
            min(start_efficiency * (1 + daily_gain) ** (ramp_days - 1), Decimal(1)), Decimal(1)
        ),
        target_reached_day=target_day,
    )


@C("pieces:i cycle_seconds stations:i efficiency_bp:bp shift_minutes=480")
def press_capacity_plan(values: Values) -> dict[str, object]:
    """Pressing stations and shifts needed for a finishing quantity.

    Press cycle time per piece divided across stations at stated
    efficiency gives hourly throughput; shifts round up because a
    part shift still crews the pressing table. Utilisation of the
    final shift shows whether overtime or another station is due.
    """
    piece_count = values.positive_int("pieces")
    cycle_seconds = values.positive("cycle_seconds")
    station_count = values.positive_int("stations")
    efficiency = values.bp_frac("efficiency_bp")
    if efficiency <= 0:
        raise unusable("out_of_range", "efficiency_bp must be positive")
    shift_minutes = values.positive("shift_minutes")
    pieces_per_hour = Decimal(station_count) * Decimal(3600) / cycle_seconds * efficiency
    required_hours = Decimal(piece_count) / pieces_per_hour
    shift_hours = shift_minutes / 60
    shifts = ceil(required_hours / shift_hours)
    capacity_pieces = pieces_per_hour * shift_hours * shifts
    return verdict_payload(
        "press_overtime" if shifts > 1 else "press_within_shift",
        pieces=piece_count,
        stations=station_count,
        pieces_per_hour=v.quantize(pieces_per_hour),
        required_hours=v.quantize(required_hours, "0.0001"),
        shifts=shifts,
        capacity_pieces=ceil(capacity_pieces),
        shift_utilisation_pct=pct(Decimal(piece_count), capacity_pieces),
    )


@C("operation_minutes:t operators:t target_pitch_minutes")
def finishing_line_balance(values: Values) -> dict[str, object]:
    """Finishing operation load against target pitch, station by station.

    Each operation's effective pitch is minutes per piece divided
    by its operators; operations above target pitch starve the
    packing table. Total operator-minutes per piece states the
    labour content the balance must staff.
    """
    operation_minutes = values.decimal_list("operation_minutes")
    operator_counts = values.decimal_list("operators")
    operations = paired_lengths(operation_minutes, operator_counts, "operation_minutes/operators")
    if any(minutes <= 0 for minutes in operation_minutes) or any(
        count <= 0 or count != count.to_integral_value() for count in operator_counts
    ):
        raise unusable("out_of_range", "operation minutes and operators must be positive")
    target_pitch = values.positive("target_pitch_minutes")
    effective_pitches = [
        operation_minutes[slot] / operator_counts[slot] for slot in range(operations)
    ]
    overloaded = [slot for slot, pitch in enumerate(effective_pitches) if pitch > target_pitch]
    bottleneck_pitch = max(effective_pitches)
    return verdict_payload(
        "finishing_overloaded" if overloaded else "finishing_balanced",
        operations=operations,
        total_operators=ceil(sum(operator_counts, Decimal(0))),
        labour_minutes_per_piece=v.quantize(sum(operation_minutes, Decimal(0)), "0.0001"),
        bottleneck_operation_index=effective_pitches.index(bottleneck_pitch),
        bottleneck_pitch_minutes=v.quantize(bottleneck_pitch, "0.0001"),
        overloaded_operations=",".join(str(slot) for slot in overloaded),
        pieces_per_hour_at_bottleneck=v.quantize(Decimal(60) / bottleneck_pitch),
    )


@C("cycle_minutes:t machines:i")
def dye_machine_scheduling(values: Values) -> dict[str, object]:
    """Dye batch makespan when batches assign to the earliest free machine.

    Dye machines cannot preempt a batch, and long dark shades should
    start first; greedy earliest-machine assignment in listed order
    is the schedule the dyehouse runs. Average completion shows how
    long fabric waits in process, not only when the last batch ends.
    """
    cycle_minutes = values.decimal_list("cycle_minutes")
    if any(cycle <= 0 for cycle in cycle_minutes):
        raise unusable("out_of_range", "cycle_minutes entries must be positive")
    machine_count = values.positive_int("machines")
    machine_free_at = [Decimal(0)] * machine_count
    completion_times: list[Decimal] = []
    for cycle in cycle_minutes:
        earliest_machine = min(range(machine_count), key=lambda slot: machine_free_at[slot])
        machine_free_at[earliest_machine] += cycle
        completion_times.append(machine_free_at[earliest_machine])
    makespan = max(machine_free_at)
    total_cycle = sum(cycle_minutes, Decimal(0))
    return verdict_payload(
        "dyehouse_balanced"
        if total_cycle / (makespan * machine_count) >= Decimal("0.85")
        else "dyehouse_imbalanced",
        batches=len(cycle_minutes),
        machines=machine_count,
        makespan_minutes=v.quantize(makespan),
        makespan_hours=v.quantize(makespan / 60, "0.0001"),
        average_completion_minutes=v.quantize(
            sum(completion_times, Decimal(0)) / len(completion_times)
        ),
        machine_utilisation_pct=pct(total_cycle, makespan * machine_count),
    )


@C("load_kg:t capacity_kg cycle_minutes:i")
def wash_machine_load_factor(values: Values) -> dict[str, object]:
    """Wash load factor and underloaded cycles against machine capacity.

    Underloading a wash machine wastes water, chemical and cycle
    time per garment; overloading ruins wash effect. Load factor
    per cycle is averaged, and cycles under seventy percent are
    counted as the consolidation opportunity.
    """
    load_weights = values.decimal_list("load_kg")
    capacity = values.positive("capacity_kg")
    cycle_minutes = values.positive_int("cycle_minutes")
    if any(load <= 0 or load > capacity for load in load_weights):
        raise unusable("out_of_range", "each load_kg entry must fit machine capacity")
    load_factors = [load / capacity for load in load_weights]
    average_factor = sum(load_factors, Decimal(0)) / len(load_factors)
    underloaded = sum(1 for factor in load_factors if factor < Decimal("0.7"))
    total_kg = sum(load_weights, Decimal(0))
    return verdict_payload(
        "wash_underloaded" if underloaded else "wash_well_loaded",
        loads=len(load_weights),
        total_kg=v.quantize(total_kg),
        average_load_kg=v.quantize(total_kg / len(load_weights)),
        average_load_factor_pct=pct(average_factor, Decimal(1)),
        underloaded_loads=underloaded,
        machine_hours=v.quantize(Decimal(len(load_weights) * cycle_minutes) / 60, "0.0001"),
        kg_per_machine_hour=v.quantize(
            total_kg / (Decimal(len(load_weights) * cycle_minutes) / 60)
        ),
    )


@C("pieces:i colours:i setup_minutes_per_colour speed_pieces_per_hour tables:i efficiency_bp:bp")
def print_table_repeat(values: Values) -> dict[str, object]:
    """Screen-print setup share against run time for a colour count.

    Every colour adds a screen setup before the first repeat prints;
    short runs of many colours spend more time setting than
    printing. Setup share names when digital printing or colour
    reduction beats the table.
    """
    piece_count = values.positive_int("pieces")
    colour_count = values.positive_int("colours")
    setup_minutes = values.positive("setup_minutes_per_colour")
    speed = values.positive("speed_pieces_per_hour")
    table_count = values.positive_int("tables")
    efficiency = values.bp_frac("efficiency_bp")
    if efficiency <= 0:
        raise unusable("out_of_range", "efficiency_bp must be positive")
    setup_hours = Decimal(colour_count) * setup_minutes / 60
    run_hours = Decimal(piece_count) / (speed * table_count * efficiency)
    total_hours = setup_hours + run_hours
    return verdict_payload(
        "setup_dominated" if setup_hours > run_hours else "print_run_efficient",
        pieces=piece_count,
        colours=colour_count,
        setup_hours=v.quantize(setup_hours, "0.0001"),
        run_hours=v.quantize(run_hours, "0.0001"),
        total_hours=v.quantize(total_hours, "0.0001"),
        setup_share_pct=pct(setup_hours, total_hours),
        effective_pieces_per_hour=v.quantize(Decimal(piece_count) / total_hours),
    )


@C("metres speed_m_per_minute tables:i total_stop_minutes=0")
def inspection_table_throughput(values: Values) -> dict[str, object]:
    """Fabric inspection hours from table speed and defect stop time.

    Inspection runs at table speed until defects stop the roll for
    marking and cutting out; stop minutes are charged across tables
    in parallel. Effective metres per hour is the rate planning
    should use, not the table's nameplate speed.
    """
    fabric_metres = values.positive("metres")
    table_speed = values.positive("speed_m_per_minute")
    table_count = values.positive_int("tables")
    stop_minutes = (
        values.decimal("total_stop_minutes") if "total_stop_minutes" in values else Decimal(0)
    )
    running_minutes = fabric_metres / (table_speed * table_count)
    elapsed_minutes = running_minutes + stop_minutes / table_count
    elapsed_hours = elapsed_minutes / 60
    return verdict_payload(
        "inspection_stop_heavy"
        if stop_minutes / table_count > running_minutes / 4
        else "inspection_flowing",
        metres=v.quantize(fabric_metres, "0.001"),
        tables=table_count,
        running_minutes=v.quantize(running_minutes),
        elapsed_minutes=v.quantize(elapsed_minutes),
        elapsed_hours=v.quantize(elapsed_hours, "0.0001"),
        effective_metres_per_hour=v.quantize(fabric_metres / elapsed_hours),
        stop_share_pct=pct(stop_minutes / table_count, elapsed_minutes)
        if elapsed_minutes
        else None,
    )


OPERATIONS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
