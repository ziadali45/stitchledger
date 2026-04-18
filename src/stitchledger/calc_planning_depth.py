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


PLANNING_DEPTH_CALCS = calcs_from(__name__)
