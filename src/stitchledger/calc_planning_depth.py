"""Planning depth: critical chains, milestone risk and recovery pace.

Time-and-action planning fails in the gaps between the headline
dates: parallel paths merging late, float eroding faster than the
chain completes, milestone slip that recovers on paper only. Each
model states its list inputs and answers in exact Decimal days,
pieces or basis points, with the verdict threshold declared in the
body rather than buried in a score.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, ceil, paired_lengths, pct
from stitchledger.engine import planning as C
from stitchledger.errors import out_of_range


def _positive_days(values: Values, name: str) -> list[Decimal]:
    """Day list whose every entry must be a real duration."""
    entries = values.decimal_list(name)
    if any(entry <= 0 for entry in entries):
        raise out_of_range(f"{name} entries must be positive", field=name)
    return entries


@C("durations:t deadline_days:i buffer_days:i=0")
def critical_chain_slack(values: Values) -> CalcResult:
    """Serial critical chain against deadline less its stated buffer.

    The buffer is reserved before slack is judged, so a chain that
    only fits by spending its buffer reads tight, not covered. The
    longest task share names where crashing would actually bite.
    """
    durations = _positive_days(values, "durations")
    deadline = values.positive_int("deadline_days")
    buffer_days = values.nonnegative_int("buffer_days")
    chain = sum(durations, Decimal(0))
    longest = max(durations)
    slack = Decimal(deadline - buffer_days) - chain
    if slack < 0:
        verdict = "chain_late"
    elif slack <= 2:
        verdict = "chain_tight"
    else:
        verdict = "chain_covered"
    return verdict, {
        "tasks": len(durations),
        "chain_days": v.quantize(chain),
        "longest_task_days": v.quantize(longest),
        "longest_share_pct": pct(longest, chain),
        "buffer_days": buffer_days,
        "slack_days": v.quantize(slack),
    }


@C("path_a_days:t path_b_days:t merge_days:i deadline_days:i")
def parallel_path_merge(values: Values) -> CalcResult:
    """Two parallel paths merging into one finishing stage.

    Only the longer path drives the finish; the shorter path float
    is stated so effort is not spent crashing work that already
    waits at the merge.
    """
    path_a = sum(_positive_days(values, "path_a_days"), Decimal(0))
    path_b = sum(_positive_days(values, "path_b_days"), Decimal(0))
    merge = values.nonnegative_int("merge_days")
    deadline = values.positive_int("deadline_days")
    finish = max(path_a, path_b) + merge
    slack = Decimal(deadline) - finish
    if slack < 0:
        verdict = "merge_late"
    elif path_a > path_b:
        verdict = "path_a_critical"
    elif path_b > path_a:
        verdict = "path_b_critical"
    else:
        verdict = "paths_balanced"
    return verdict, {
        "path_a_days": v.quantize(path_a),
        "path_b_days": v.quantize(path_b),
        "finish_day": v.quantize(finish),
        "shorter_path_float_days": v.quantize(abs(path_a - path_b)),
        "slack_days": v.quantize(slack),
    }


@C("planned_days:t actual_days:t")
def milestone_slip_ladder(values: Values) -> CalcResult:
    """Cumulative milestone slip, worst point and recovery stated.

    Planned and actual are cumulative day numbers per milestone in
    order; the worst slip and how much of it was recovered by the
    final milestone separate a scare from a trend.
    """
    planned = _positive_days(values, "planned_days")
    actual = values.decimal_list("actual_days")
    milestones = paired_lengths(planned, actual, "planned_days/actual_days")
    slips = [done - due for due, done in zip(planned, actual, strict=True)]
    worst = max(slips)
    final = slips[-1]
    if final > 2:
        verdict = "milestone_slipping"
    elif final > 0:
        verdict = "milestone_watch"
    else:
        verdict = "milestone_held"
    return verdict, {
        "milestones": milestones,
        "slips_days": ",".join(str(v.quantize(slip)) for slip in slips),
        "worst_slip_days": v.quantize(worst),
        "worst_milestone": slips.index(worst) + 1,
        "final_slip_days": v.quantize(final),
        "recovered_days": v.quantize(worst - final),
    }


@C("tasks_total:i tasks_done:i elapsed_days:i planned_days:i")
def tna_completion_forecast(values: Values) -> CalcResult:
    """Completion forecast from the pace tasks actually closed at.

    Remaining tasks are priced at the demonstrated closing pace,
    not the planned one; zero done refuses because no pace exists
    to forecast from.
    """
    total = values.positive_int("tasks_total")
    done = values.nonnegative_int("tasks_done")
    elapsed = values.positive_int("elapsed_days")
    planned = values.positive_int("planned_days")
    if done > total:
        raise out_of_range("tasks_done cannot exceed tasks_total", field="tasks_done")
    if done == 0:
        raise out_of_range("tasks_done must be positive to forecast pace", field="tasks_done")
    remaining = total - done
    forecast_remaining = ceil(Decimal(remaining * elapsed) / done) if remaining else 0
    forecast_total = elapsed + forecast_remaining
    slip = forecast_total - planned
    if slip > 0:
        verdict = "forecast_late"
    elif slip == 0:
        verdict = "forecast_exact"
    else:
        verdict = "forecast_early"
    return verdict, {
        "tasks_remaining": remaining,
        "pace_tasks_per_day": v.quantize(Decimal(done) / elapsed),
        "forecast_remaining_days": forecast_remaining,
        "forecast_total_days": forecast_total,
        "slip_days": slip,
    }


@C("overdue_tasks:i blocked_tasks:i due_soon_tasks:i open_tasks:i days_to_ship:i")
def milestone_risk_weighted(values: Values) -> CalcResult:
    """Weighted open-milestone risk: blocked weighs most, then overdue.

    The three risk buckets are disjoint counts of the open tasks;
    weights are five for blocked, three for overdue and one for due
    soon, scored against the all-blocked maximum so the percent
    can be argued with component by component.
    """
    overdue = values.nonnegative_int("overdue_tasks")
    blocked = values.nonnegative_int("blocked_tasks")
    due_soon = values.nonnegative_int("due_soon_tasks")
    open_tasks = values.positive_int("open_tasks")
    days_to_ship = values.nonnegative_int("days_to_ship")
    if overdue + blocked + due_soon > open_tasks:
        raise out_of_range("risk buckets cannot exceed open_tasks", field="open_tasks")
    points = overdue * 3 + blocked * 5 + due_soon
    risk_pct = pct(Decimal(points), Decimal(open_tasks * 5))
    pressure = Decimal(open_tasks) / days_to_ship if days_to_ship else Decimal(open_tasks)
    if risk_pct >= 50:
        verdict = "risk_critical"
    elif risk_pct >= 25:
        verdict = "risk_watch"
    else:
        verdict = "risk_contained"
    return verdict, {
        "weighted_points": points,
        "maximum_points": open_tasks * 5,
        "risk_pct": risk_pct,
        "open_tasks_per_day": v.quantize(pressure),
    }


@C("float_start_days float_now_days elapsed_days:i horizon_days:i")
def float_erosion_rate(values: Values) -> CalcResult:
    """Float erosion rate projected to the planning horizon.

    Float that shrank over the elapsed window is projected at the
    same daily rate; the day float reaches zero is stated so the
    recovery decision has a date, not a mood.
    """
    start = values.positive("float_start_days")
    now = values.decimal("float_now_days")
    elapsed = values.positive_int("elapsed_days")
    horizon = values.positive_int("horizon_days")
    erosion = start - now
    if erosion <= 0:
        raise out_of_range("float_now_days must be below float_start_days", field="float_now_days")
    rate = erosion / elapsed
    projected = now - rate * horizon
    if projected < 0:
        verdict = "float_exhausted"
    elif projected <= 1:
        verdict = "float_critical"
    else:
        verdict = "float_holding"
    return verdict, {
        "erosion_days": v.quantize(erosion),
        "erosion_per_day": v.quantize(rate, "0.0001"),
        "projected_float_days": v.quantize(projected),
        "days_to_zero_float": v.quantize(now / rate),
    }


@C("remaining_days:i available_days:i overtime_bp:bp parallel_lines:i=1")
def deadline_recovery_plan(values: Values) -> CalcResult:
    """Recovery capacity from overtime and parallel lines, stated.

    Effective capacity multiplies available days by parallel lines
    and the overtime fraction; the overtime that would actually
    close the gap is solved for, not guessed.
    """
    remaining = values.positive_int("remaining_days")
    available = values.positive_int("available_days")
    overtime = values.bp_frac("overtime_bp")
    lines = values.positive_int("parallel_lines")
    base_capacity = Decimal(available * lines)
    effective = base_capacity * (1 + overtime)
    shortfall = max(Decimal(remaining) - effective, Decimal(0))
    required_bp = ceil(max(Decimal(remaining) / base_capacity - 1, Decimal(0)) * 10_000)
    return "recovery_covered" if shortfall == 0 else "recovery_short", {
        "base_capacity_days": v.quantize(base_capacity),
        "effective_capacity_days": v.quantize(effective),
        "shortfall_days": v.quantize(shortfall),
        "required_overtime_bp": required_bp,
    }


@C("optimistic_days:t most_likely_days:t pessimistic_days:t deadline_days")
def pert_chain_forecast(values: Values) -> CalcResult:
    """PERT chain expectation and spread against the deadline.

    Each task contributes (optimistic + 4*likely + pessimistic)/6
    expected days and ((pessimistic - optimistic)/6)^2 variance;
    the deadline distance in sigmas states how much luck the plan
    is asking for.
    """
    optimistic = _positive_days(values, "optimistic_days")
    likely = _positive_days(values, "most_likely_days")
    pessimistic = _positive_days(values, "pessimistic_days")
    paired_lengths(optimistic, likely, "optimistic_days/most_likely_days")
    tasks = paired_lengths(optimistic, pessimistic, "optimistic_days/pessimistic_days")
    deadline = values.positive("deadline_days")
    expected = Decimal(0)
    variance = Decimal(0)
    for low, mode, high in zip(optimistic, likely, pessimistic, strict=True):
        if not low <= mode <= high:
            raise out_of_range(
                "each task needs optimistic <= most likely <= pessimistic", field="most_likely_days"
            )
        expected += (low + 4 * mode + high) / 6
        variance += ((high - low) / 6) ** 2
    sigma = variance.sqrt()
    if sigma == 0:
        raise out_of_range("pessimistic_days must exceed optimistic_days", field="pessimistic_days")
    slack = deadline - expected
    z_score = slack / sigma
    if slack < 0:
        verdict = "pert_late"
    elif z_score < 1:
        verdict = "pert_tight"
    else:
        verdict = "pert_covered"
    return verdict, {
        "tasks": tasks,
        "expected_days": v.quantize(expected),
        "sigma_days": v.quantize(sigma),
        "slack_days": v.quantize(slack),
        "deadline_sigmas": v.quantize(z_score),
    }


@C("milestones_total:i milestones_done:i days_remaining:i current_pace_per_day")
def milestone_pace_needed(values: Values) -> CalcResult:
    """Milestone closing pace required against the demonstrated pace.

    The ratio of required to current pace is the stretch being
    asked of the team; above 1.25 the plan needs people or scope
    relief, not exhortation.
    """
    total = values.positive_int("milestones_total")
    done = values.nonnegative_int("milestones_done")
    days = values.positive_int("days_remaining")
    current = values.positive("current_pace_per_day")
    if done > total:
        raise out_of_range(
            "milestones_done cannot exceed milestones_total", field="milestones_done"
        )
    remaining = total - done
    required = Decimal(remaining) / days
    ratio = required / current
    if ratio > Decimal("1.25"):
        verdict = "pace_stretch"
    elif ratio > 1:
        verdict = "pace_tight"
    else:
        verdict = "pace_held"
    return verdict, {
        "milestones_remaining": remaining,
        "required_pace_per_day": v.quantize(required),
        "current_pace_per_day": v.quantize(current),
        "pace_ratio": v.quantize(ratio, "0.0001"),
    }


@C("on_time_tasks:i late_tasks:i blocked_tasks:i waived_tasks:i")
def schedule_health_index(values: Values) -> CalcResult:
    """Declared schedule health index over closed and stuck tasks.

    On-time tasks score 100, waived 50, late -25 and blocked -50,
    averaged over every task stated; the raw index is reported
    unclamped so a deeply stuck plan reads below zero.
    """
    on_time = values.nonnegative_int("on_time_tasks")
    late = values.nonnegative_int("late_tasks")
    blocked = values.nonnegative_int("blocked_tasks")
    waived = values.nonnegative_int("waived_tasks")
    total = on_time + late + blocked + waived
    if total == 0:
        raise out_of_range("at least one task must be stated", field="on_time_tasks")
    score = Decimal(on_time * 100 + waived * 50 - late * 25 - blocked * 50) / total
    if score >= 80:
        verdict = "schedule_healthy"
    elif score >= 50:
        verdict = "schedule_watch"
    else:
        verdict = "schedule_critical"
    return verdict, {
        "tasks": total,
        "health_index": v.quantize(score),
        "on_time_pct": pct(Decimal(on_time), Decimal(total)),
        "blocked_pct": pct(Decimal(blocked), Decimal(total)),
    }


@C("booked_minutes:t available_minutes:t")
def line_loading_horizon(values: Values) -> CalcResult:
    """Booked against available minutes across a loading horizon.

    Periods pair in order; the peak period load is stated beside
    the horizon average because one overloaded week hides inside a
    comfortable-looking total.
    """
    booked = values.decimal_list("booked_minutes")
    available = _positive_days(values, "available_minutes")
    periods = paired_lengths(booked, available, "booked_minutes/available_minutes")
    total_booked = sum(booked, Decimal(0))
    total_available = sum(available, Decimal(0))
    load_pct = pct(total_booked, total_available)
    peak_pct = max(pct(load, cap) for load, cap in zip(booked, available, strict=True))
    if load_pct > 100:
        verdict = "horizon_overloaded"
    elif load_pct > 90:
        verdict = "horizon_tight"
    else:
        verdict = "horizon_covered"
    return verdict, {
        "periods": periods,
        "booked_minutes": v.quantize(total_booked),
        "available_minutes": v.quantize(total_available),
        "load_pct": load_pct,
        "peak_period_load_pct": peak_pct,
        "overloaded_periods": sum(
            1 for load, cap in zip(booked, available, strict=True) if load > cap
        ),
        "spare_minutes": v.quantize(total_available - total_booked),
    }


@C("demand_pieces:t weekly_capacity:i")
def capacity_backlog_carryover(values: Values) -> CalcResult:
    """Weekly demand against fixed capacity with backlog carried over.

    Unmet demand does not vanish at week end; it queues into the
    next week, and the peak queue is the overtime or subcontract
    quantity the plan must find.
    """
    demand = values.int_list("demand_pieces")
    capacity = values.positive_int("weekly_capacity")
    backlog = 0
    peak = 0
    weeks_in_backlog = 0
    for week_demand in demand:
        backlog = max(backlog + week_demand - capacity, 0)
        peak = max(peak, backlog)
        weeks_in_backlog += 1 if backlog else 0
    return "backlog_cleared" if backlog == 0 else "backlog_remaining", {
        "weeks": len(demand),
        "total_demand_pieces": sum(demand),
        "total_capacity_pieces": capacity * len(demand),
        "peak_backlog_pieces": peak,
        "weeks_in_backlog": weeks_in_backlog,
        "final_backlog_pieces": backlog,
    }


def _sequence_outcome(
    order: list[int], processing: list[Decimal], due: list[Decimal]
) -> tuple[Decimal, Decimal, int]:
    """Makespan, worst lateness and tardy count for a stated order."""
    clock = Decimal(0)
    worst = Decimal(0)
    tardy = 0
    for lot in order:
        clock += processing[lot]
        lateness = clock - due[lot]
        worst = max(worst, lateness)
        tardy += 1 if lateness > 0 else 0
    return clock, worst, tardy


@C("processing_days:t due_days:t")
def order_sequence_edd(values: Values) -> CalcResult:
    """Earliest-due-date order sequence with lateness simulated.

    Orders run in due-date order (input order breaks ties); the
    worst lateness is the smallest maximum lateness any sequence
    can achieve, so a tardy answer here is a capacity problem.
    """
    processing = _positive_days(values, "processing_days")
    due = _positive_days(values, "due_days")
    orders = paired_lengths(processing, due, "processing_days/due_days")
    order = sorted(range(orders), key=lambda lot: (due[lot], lot))
    makespan, worst, tardy = _sequence_outcome(order, processing, due)
    return "edd_tardy" if tardy else "edd_on_time", {
        "orders": orders,
        "sequence": ",".join(str(lot + 1) for lot in order),
        "makespan_days": v.quantize(makespan),
        "max_lateness_days": v.quantize(worst),
        "tardy_orders": tardy,
    }


@C("processing_days:t due_days:t")
def order_sequence_spt(values: Values) -> CalcResult:
    """Shortest-processing-time sequence with mean flow stated.

    SPT minimises mean flow time, which is work-in-progress and
    cash tied on the floor; the tardy count prices that choice
    against the due dates it may sacrifice.
    """
    processing = _positive_days(values, "processing_days")
    due = _positive_days(values, "due_days")
    orders = paired_lengths(processing, due, "processing_days/due_days")
    order = sorted(range(orders), key=lambda lot: (processing[lot], lot))
    clock = Decimal(0)
    flow_total = Decimal(0)
    tardy = 0
    for lot in order:
        clock += processing[lot]
        flow_total += clock
        tardy += 1 if clock > due[lot] else 0
    return "spt_tardy" if tardy else "spt_on_time", {
        "orders": orders,
        "sequence": ",".join(str(lot + 1) for lot in order),
        "makespan_days": v.quantize(clock),
        "mean_flow_days": v.quantize(flow_total / orders),
        "tardy_orders": tardy,
    }


@C("processing_days:t due_days:t weights:t")
def weighted_sequence_wspt(values: Values) -> CalcResult:
    """Weighted shortest processing time sequence, tardiness priced.

    Orders run by processing-over-weight ratio, the WSPT rule that
    minimises weighted flow; weighted tardiness then states what
    the heavy orders still cost in late days.
    """
    processing = _positive_days(values, "processing_days")
    due = _positive_days(values, "due_days")
    weights = _positive_days(values, "weights")
    orders = paired_lengths(processing, due, "processing_days/due_days")
    paired_lengths(processing, weights, "processing_days/weights")
    order = sorted(range(orders), key=lambda lot: (processing[lot] / weights[lot], lot))
    clock = Decimal(0)
    weighted_flow = Decimal(0)
    weighted_tardiness = Decimal(0)
    tardy = 0
    for lot in order:
        clock += processing[lot]
        weighted_flow += weights[lot] * clock
        if clock > due[lot]:
            tardy += 1
            weighted_tardiness += weights[lot] * (clock - due[lot])
    return "wspt_tardy" if tardy else "wspt_on_time", {
        "orders": orders,
        "sequence": ",".join(str(lot + 1) for lot in order),
        "makespan_days": v.quantize(clock),
        "weighted_flow_days": v.quantize(weighted_flow),
        "weighted_tardiness_days": v.quantize(weighted_tardiness),
        "tardy_orders": tardy,
    }


@C("order_minutes:t changeover_minutes setups:i available_minutes")
def changeover_aware_loading(values: Values) -> CalcResult:
    """Line loading including the changeovers the order mix forces.

    Booked sewing minutes alone flatter a many-style week; each
    setup consumes stated changeover minutes before a piece sews,
    at most one setup per order.
    """
    orders = _positive_days(values, "order_minutes")
    changeover = values.decimal("changeover_minutes")
    setups = values.nonnegative_int("setups")
    available = values.positive("available_minutes")
    if setups > len(orders):
        raise out_of_range("setups cannot exceed the order count", field="setups")
    production = sum(orders, Decimal(0))
    changeover_total = changeover * setups
    load = production + changeover_total
    load_pct = pct(load, available)
    if load > available:
        verdict = "changeover_overloaded"
    elif load_pct > 90:
        verdict = "changeover_tight"
    else:
        verdict = "changeover_covered"
    return verdict, {
        "orders": len(orders),
        "production_minutes": v.quantize(production),
        "changeover_minutes_total": v.quantize(changeover_total),
        "load_minutes": v.quantize(load),
        "load_pct": load_pct,
        "spare_minutes": v.quantize(available - load),
    }


@C("station_rates:t demand_pieces:i days:i")
def bottleneck_drum_pace(values: Values) -> CalcResult:
    """Drum pace from the slowest station against dated demand.

    The line ships at its bottleneck rate however fast the other
    stations run; the drum station is named so relief goes to the
    constraint, not the average.
    """
    rates = _positive_days(values, "station_rates")
    demand = values.positive_int("demand_pieces")
    days = values.positive_int("days")
    drum = min(rates)
    output = drum * days
    shortfall = max(Decimal(demand) - output, Decimal(0))
    return "drum_short" if shortfall else "drum_covered", {
        "stations": len(rates),
        "drum_station": rates.index(drum) + 1,
        "drum_rate_per_day": v.quantize(drum),
        "output_pieces": v.quantize(output),
        "required_rate_per_day": v.quantize(Decimal(demand) / days),
        "shortfall_pieces": v.quantize(shortfall),
    }


@C("backlog_pieces:i daily_output:i available_days:i overtime_pieces_per_hour")
def overtime_backlog_clearance(values: Values) -> CalcResult:
    """Overtime hours needed to clear a backlog inside the window.

    Normal output covers what it covers; the remaining gap is
    priced in overtime hours at the stated hourly rate, and more
    than four hours a day reads excessive rather than heroic.
    """
    backlog = values.positive_int("backlog_pieces")
    daily = values.positive_int("daily_output")
    days = values.positive_int("available_days")
    hourly = values.positive("overtime_pieces_per_hour")
    normal = daily * days
    gap = max(backlog - normal, 0)
    exact_hours = Decimal(gap) / hourly
    whole_hours = ceil(exact_hours)
    hours_per_day = Decimal(whole_hours) / days
    if gap == 0:
        verdict = "backlog_covered"
    elif hours_per_day > 4:
        verdict = "overtime_excessive"
    else:
        verdict = "overtime_needed"
    return verdict, {
        "normal_output_pieces": normal,
        "gap_pieces": gap,
        "overtime_hours": v.quantize(exact_hours),
        "whole_overtime_hours": whole_hours,
        "overtime_hours_per_day": v.quantize(hours_per_day),
    }


@C("line_capacities:t total_minutes")
def multi_line_load_split(values: Values) -> CalcResult:
    """Total booked minutes split across lines in capacity proportion.

    Each line takes the share its capacity represents, so every
    line reads the same load percent; the split is stated per line
    in input order for the loading board.
    """
    capacities = _positive_days(values, "line_capacities")
    total = values.positive("total_minutes")
    capacity_sum = sum(capacities, Decimal(0))
    shares = [total * capacity / capacity_sum for capacity in capacities]
    load_pct = pct(total, capacity_sum)
    if total > capacity_sum:
        verdict = "split_overloaded"
    elif load_pct > 90:
        verdict = "split_tight"
    else:
        verdict = "split_covered"
    return verdict, {
        "lines": len(capacities),
        "capacity_minutes": v.quantize(capacity_sum),
        "shares_minutes": ",".join(str(v.quantize(share)) for share in shares),
        "load_pct": load_pct,
        "spare_minutes": v.quantize(capacity_sum - total),
    }


@C("base_daily_pieces:i ramp_bp:bp weeks:i target_pieces:i working_days_per_week:i=5")
def ramp_capacity_plan(values: Values) -> CalcResult:
    """Weekly output ramp compounding toward a target quantity.

    Daily output grows by the stated basis points each week, exact
    Decimal compounding; the week the cumulative output reaches
    target is stated, or zero when the ramp falls short.
    """
    base = values.positive_int("base_daily_pieces")
    ramp = values.bp_frac("ramp_bp")
    weeks = values.positive_int("weeks")
    target = values.positive_int("target_pieces")
    working_days = values.positive_int("working_days_per_week")
    if working_days > 7:
        raise out_of_range("working_days_per_week cannot exceed 7", field="working_days_per_week")
    cumulative = Decimal(0)
    reached_week = 0
    daily = Decimal(base)
    for week in range(1, weeks + 1):
        daily = Decimal(base) * (1 + ramp) ** (week - 1)
        cumulative += daily * working_days
        if reached_week == 0 and cumulative >= target:
            reached_week = week
    shortfall = max(Decimal(target) - cumulative, Decimal(0))
    return "ramp_reaches" if reached_week else "ramp_short", {
        "weeks": weeks,
        "final_daily_pieces": v.quantize(daily),
        "total_output_pieces": v.quantize(cumulative),
        "target_reached_week": reached_week,
        "shortfall_pieces": v.quantize(shortfall),
    }


@C("ready_days:t window_close_day:i transit_days:i arrival_deadline_day:i")
def consolidation_window_fit(values: Values) -> CalcResult:
    """Orders ready by the consolidation window close, arrival stated.

    The consolidated shipment sails at window close with what is
    ready; orders ready later are left behind by name of count,
    and arrival slack is judged against the buyer deadline.
    """
    ready = values.decimal_list("ready_days")
    close = values.nonnegative_int("window_close_day")
    transit = values.positive_int("transit_days")
    deadline = values.positive_int("arrival_deadline_day")
    ready_by_close = sum(1 for day in ready if day <= close)
    left_behind = len(ready) - ready_by_close
    arrival = close + transit
    slack = deadline - arrival
    if slack < 0:
        verdict = "arrival_late"
    elif left_behind:
        verdict = "window_missed_orders"
    else:
        verdict = "window_fits"
    return verdict, {
        "orders": len(ready),
        "ready_by_close": ready_by_close,
        "left_behind": left_behind,
        "last_ready_day": v.quantize(max(ready)),
        "arrival_day": arrival,
        "arrival_slack_days": slack,
    }


@C("cartons:t container_capacity:i window_days:i cartons_per_day:i")
def shipment_split_windows(values: Values) -> CalcResult:
    """Cartons split over containers and packing windows, exact.

    Packing rate decides how many sailing windows the consignment
    spans; container count alone hides a consignment that packs
    too slowly for the first vessel.
    """
    cartons = values.int_list("cartons")
    capacity = values.positive_int("container_capacity")
    window = values.positive_int("window_days")
    per_day = values.positive_int("cartons_per_day")
    if any(count <= 0 for count in cartons):
        raise out_of_range("cartons entries must be positive", field="cartons")
    total = sum(cartons)
    containers = ceil(Decimal(total) / capacity)
    packing_days = ceil(Decimal(total) / per_day)
    windows = ceil(Decimal(packing_days) / window)
    return "split_windows_needed" if windows > 1 else "single_window", {
        "orders": len(cartons),
        "total_cartons": total,
        "containers": containers,
        "last_container_cartons": total - (containers - 1) * capacity,
        "packing_days": packing_days,
        "windows_needed": windows,
    }


@C("cartons_waiting:i packing_rate_per_day:i days_to_cutoff:i")
def cutoff_queue_clearance(values: Values) -> CalcResult:
    """Packing queue clearance against the booking cutoff.

    Days needed at the demonstrated packing rate against days
    left, with the daily rate that would exactly clear stated so
    overtime can be sized instead of hoped for.
    """
    waiting = values.positive_int("cartons_waiting")
    rate = values.positive_int("packing_rate_per_day")
    days_left = values.nonnegative_int("days_to_cutoff")
    days_needed = ceil(Decimal(waiting) / rate)
    slack = days_left - days_needed
    required = ceil(Decimal(waiting) / days_left) if days_left else waiting
    if slack < 0:
        verdict = "cutoff_missed"
    elif slack == 0:
        verdict = "cutoff_exact"
    elif slack == 1:
        verdict = "cutoff_tight"
    else:
        verdict = "cutoff_comfortable"
    return verdict, {
        "days_needed": days_needed,
        "slack_days": slack,
        "required_cartons_per_day": required,
    }


@C("separate_costs_cents:t consolidated_cost:m")
def consolidation_savings(values: Values) -> CalcResult:
    """Separate shipment costs against one consolidated shipment.

    Separate costs state in exact cents per shipment; the
    consolidated price states as money and converts once, so the
    saving percent never passes through a float.
    """
    separate = values.decimal_list("separate_costs_cents")
    consolidated = values.integer("consolidated_cost")
    if any(cost <= 0 for cost in separate):
        raise out_of_range(
            "separate_costs_cents entries must be positive", field="separate_costs_cents"
        )
    separate_total = sum(separate, Decimal(0))
    saving = separate_total - consolidated
    if saving > 0:
        verdict = "consolidation_saves"
    elif saving < 0:
        verdict = "consolidation_costs_more"
    else:
        verdict = "consolidation_break_even"
    return verdict, {
        "shipments": len(separate),
        "separate_total_cents": v.quantize(separate_total, "1"),
        "consolidated_cents": consolidated,
        "saving_cents": v.quantize(saving, "1"),
        "saving_pct": pct(saving, separate_total),
    }


@C("order_cbm:t ready_days:t container_cbm window_close_day:i")
def container_window_loading(values: Values) -> CalcResult:
    """Container fill from orders ready inside the loading window.

    Only orders ready by window close load; deferred volume is
    stated beside fill so a well-filled container that strands an
    order does not read as a clean plan.
    """
    volumes = _positive_days(values, "order_cbm")
    ready = values.decimal_list("ready_days")
    orders = paired_lengths(volumes, ready, "order_cbm/ready_days")
    capacity = values.positive("container_cbm")
    close = values.nonnegative_int("window_close_day")
    loaded = sum(
        (volume for volume, day in zip(volumes, ready, strict=True) if day <= close), Decimal(0)
    )
    deferred = sum(volumes, Decimal(0)) - loaded
    loaded_orders = sum(1 for day in ready if day <= close)
    if loaded > capacity:
        verdict = "container_overfilled"
    elif deferred > 0:
        verdict = "orders_deferred"
    else:
        verdict = "window_loaded"
    return verdict, {
        "orders": orders,
        "loaded_orders": loaded_orders,
        "deferred_orders": orders - loaded_orders,
        "loaded_cbm": v.quantize(loaded),
        "deferred_cbm": v.quantize(deferred),
        "fill_pct": pct(loaded, capacity),
        "spare_cbm": v.quantize(capacity - loaded),
    }


@C("ready_day:i cutoff_day:i etd_day:i eta_day:i buyer_deadline_day:i")
def sailing_window_slack(values: Values) -> CalcResult:
    """Slack on each sailing-window leg, binding leg named.

    Ready, cutoff, departure and arrival must state in order; the
    smallest leg slack is where the window actually binds, which
    is rarely the leg the plan was argued about.
    """
    ready = values.nonnegative_int("ready_day")
    cutoff = values.nonnegative_int("cutoff_day")
    etd = values.nonnegative_int("etd_day")
    eta = values.nonnegative_int("eta_day")
    deadline = values.nonnegative_int("buyer_deadline_day")
    if not ready <= cutoff <= etd <= eta:
        raise out_of_range("ready, cutoff, etd and eta days must state in order", field="etd_day")
    legs = {
        "ready_to_cutoff": cutoff - ready,
        "cutoff_to_etd": etd - cutoff,
        "eta_to_deadline": deadline - eta,
    }
    binding = min(legs, key=lambda leg: legs[leg])
    if legs["eta_to_deadline"] < 0:
        verdict = "arrival_late"
    elif legs[binding] <= 1:
        verdict = "sailing_tight"
    else:
        verdict = "sailing_covered"
    return verdict, {
        "ready_to_cutoff_days": legs["ready_to_cutoff"],
        "cutoff_to_etd_days": legs["cutoff_to_etd"],
        "transit_days": eta - etd,
        "eta_to_deadline_days": legs["eta_to_deadline"],
        "binding_leg": binding,
        "binding_slack_days": legs[binding],
    }


@C("total_pieces:i packed_pieces:i min_shipment_bp:bp container_pieces:i")
def partial_shipment_plan(values: Values) -> CalcResult:
    """Ship packed pieces now or hold for the minimum shipment share.

    Below the stated minimum share the packed pieces wait; at or
    above it they ship and the remainder is priced in containers
    for the following sailing.
    """
    total = values.positive_int("total_pieces")
    packed = values.nonnegative_int("packed_pieces")
    minimum = values.bp_frac("min_shipment_bp")
    container = values.positive_int("container_pieces")
    if packed > total:
        raise out_of_range("packed_pieces cannot exceed total_pieces", field="packed_pieces")
    packed_pct = pct(Decimal(packed), Decimal(total))
    ship_now = packed if Decimal(packed) >= minimum * total else 0
    remaining = total - ship_now
    if ship_now == 0:
        verdict = "hold_for_minimum"
    elif remaining == 0:
        verdict = "ship_complete"
    else:
        verdict = "ship_partial"
    return verdict, {
        "packed_pct": packed_pct,
        "ship_now_pieces": ship_now,
        "containers_now": ceil(Decimal(ship_now) / container) if ship_now else 0,
        "remaining_pieces": remaining,
        "containers_later": ceil(Decimal(remaining) / container) if remaining else 0,
    }


@C("held_cartons:i storage_cents_per_carton_day:i hold_days:i freight_saving_cents:i")
def consolidation_hold_cost(values: Values) -> CalcResult:
    """Storage cost of holding cartons to consolidate, against saving.

    Consolidation freight saving is only real after the warehouse
    days spent waiting for the last order are paid for.
    """
    cartons = values.positive_int("held_cartons")
    rate = values.nonnegative_int("storage_cents_per_carton_day")
    days = values.nonnegative_int("hold_days")
    saving = values.nonnegative_int("freight_saving_cents")
    storage = cartons * rate * days
    net = saving - storage
    if net > 0:
        verdict = "hold_pays"
    elif net < 0:
        verdict = "hold_costs"
    else:
        verdict = "hold_break_even"
    return verdict, {"storage_cents": storage, "freight_saving_cents": saving, "net_cents": net}


@C("booked_cbm:t capacity_cbm:t")
def booking_window_utilisation(values: Values) -> CalcResult:
    """Booked volume against capacity across sailing windows.

    Windows pair in order; one overbooked sailing is named by
    count even when the horizon average still reads comfortable.
    """
    booked = values.decimal_list("booked_cbm")
    capacity = _positive_days(values, "capacity_cbm")
    windows = paired_lengths(booked, capacity, "booked_cbm/capacity_cbm")
    total_booked = sum(booked, Decimal(0))
    total_capacity = sum(capacity, Decimal(0))
    utilisation = pct(total_booked, total_capacity)
    overloaded = sum(1 for load, cap in zip(booked, capacity, strict=True) if load > cap)
    if overloaded:
        verdict = "sailing_overloaded"
    elif utilisation > 90:
        verdict = "bookings_tight"
    else:
        verdict = "bookings_covered"
    return verdict, {
        "windows": windows,
        "booked_cbm": v.quantize(total_booked),
        "capacity_cbm": v.quantize(total_capacity),
        "utilisation_pct": utilisation,
        "peak_window_pct": max(pct(load, cap) for load, cap in zip(booked, capacity, strict=True)),
        "overloaded_windows": overloaded,
        "spare_cbm": v.quantize(total_capacity - total_booked),
    }


@C("days_to_ready:t days_to_cutoff:i")
def shipment_window_risk(values: Values) -> CalcResult:
    """Per-order ready slack against one shipment cutoff.

    Each order states days until ready; slack to cutoff is judged
    per order, worst first, because consolidation sails on the
    latest order or leaves it behind.
    """
    ready = values.decimal_list("days_to_ready")
    cutoff = values.nonnegative_int("days_to_cutoff")
    slacks = [Decimal(cutoff) - day for day in ready]
    at_risk = sum(1 for slack in slacks if slack < 0)
    tight = sum(1 for slack in slacks if 0 <= slack <= 1)
    if at_risk:
        verdict = "window_at_risk"
    elif tight:
        verdict = "window_tight"
    else:
        verdict = "window_safe"
    return verdict, {
        "orders": len(ready),
        "slacks_days": ",".join(str(v.quantize(slack)) for slack in slacks),
        "worst_slack_days": v.quantize(min(slacks)),
        "at_risk_orders": at_risk,
        "tight_orders": tight,
    }


PLANNING_DEPTH_CALCS = calcs_from(__name__)
