"""Social compliance arithmetic: wages, hours, safety and grievance.

Buyer codes of conduct audit people outcomes with the same rigour
as product quality: pay against a living-wage benchmark, overtime
and rest days against stated caps, injury rates per million hours,
grievance and audit-finding closure, training and PPE coverage,
evacuation margin, wage timeliness and maternity return. Each
calculator states its threshold in parameters with a declared
default, so a stricter buyer code is a parameter change, not a code
change. Money is integer cents.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("quality")


def _count(values: Values, name: str) -> int:
    """Non-negative count parameter; zero is a real answer here."""
    value = values.integer(name)
    if value < 0:
        raise out_of_range(f"{name} must not be negative", field=name)
    return value


@C("monthly_wage_cents:i living_wage_cents:i workers:i")
def living_wage_gap(values: Values) -> dict[str, object]:
    """Gap between paid wage and a living-wage benchmark.

    The per-worker gap prices the monthly payroll cost of closing
    it across the stated workforce, so a wage commitment is a budget
    line rather than an aspiration. Pay at or above benchmark is
    named met, with the headroom stated.
    """
    wage = values.positive_int("monthly_wage_cents")
    benchmark = values.positive_int("living_wage_cents")
    workers = values.positive_int("workers")
    gap = benchmark - wage
    return verdict_payload(
        "living_wage_met" if gap <= 0 else "below_living_wage",
        gap_per_worker_cents=max(gap, 0),
        headroom_per_worker_cents=max(-gap, 0),
        wage_vs_benchmark_pct=pct(Decimal(wage), Decimal(benchmark)),
        monthly_cost_to_close_cents=max(gap, 0) * workers,
        annual_cost_to_close_cents=max(gap, 0) * workers * 12,
    )


@C("overtime_hours workers:i cap_hours_per_worker=12 period_weeks:i=4")
def overtime_cap_compliance(values: Values) -> dict[str, object]:
    """Average overtime per worker against a stated cap.

    Total overtime hides concentration: the average against cap is
    the auditable figure, and excess hours price the additional
    headcount at cap that would have absorbed them.
    """
    overtime = values.decimal("overtime_hours")
    workers = values.positive_int("workers")
    cap = values.positive("cap_hours_per_worker")
    weeks = values.positive_int("period_weeks")
    if overtime < 0:
        raise out_of_range("overtime_hours must not be negative", field="overtime_hours")
    per_worker = overtime / workers
    allowed = cap * workers
    excess = max(overtime - allowed, Decimal(0))
    return verdict_payload(
        "within_cap" if per_worker <= cap else "cap_exceeded",
        overtime_per_worker=v.quantize(per_worker),
        cap_hours_per_worker=v.quantize(cap),
        utilisation_of_cap_pct=pct(overtime, allowed),
        excess_hours=v.quantize(excess),
        extra_workers_at_cap=ceil(excess / cap) if excess else 0,
        overtime_per_worker_week=v.quantize(per_worker / weeks),
    )


@C("workers:i workers_without_rest_day:i period_days:i=28")
def rest_day_compliance(values: Values) -> dict[str, object]:
    """Share of workers who missed a weekly rest day in the period.

    One rest day in seven is the common code floor. Any worker
    without one in the period is a finding; the share states whether
    it is an exception or a roster pattern.
    """
    workers = values.positive_int("workers")
    without = _count(values, "workers_without_rest_day")
    period = values.positive_int("period_days")
    if without > workers:
        raise out_of_range("workers_without_rest_day cannot exceed workers")
    share = pct(Decimal(without), Decimal(workers))
    return verdict_payload(
        "rest_days_met" if without == 0 else "rest_day_breach",
        workers_without_rest_day=without,
        share_without_rest_pct=share,
        compliant_workers=workers - without,
        expected_rest_days_per_worker=v.quantize(Decimal(period) / 7),
        pattern="systemic" if share >= 10 else "exception" if without else "none",
    )


@C("total_hours workers:i weeks:i cap_hours_per_week=60")
def weekly_hours_average(values: Values) -> dict[str, object]:
    """Average weekly hours per worker against a stated ceiling.

    Codes cap total weekly hours including overtime. The average is
    computed from paid hours over the whole workforce and period, so
    a compliant average built on a few extreme rosters still shows
    its utilisation of the ceiling.
    """
    total = values.positive("total_hours")
    workers = values.positive_int("workers")
    weeks = values.positive_int("weeks")
    cap = values.positive("cap_hours_per_week")
    average = total / (workers * weeks)
    return verdict_payload(
        "within_ceiling" if average <= cap else "ceiling_exceeded",
        average_weekly_hours=v.quantize(average),
        cap_hours_per_week=v.quantize(cap),
        utilisation_of_ceiling_pct=pct(average, cap),
        excess_hours_per_worker_week=v.quantize(max(average - cap, Decimal(0))),
        total_worker_weeks=workers * weeks,
    )


@C("raised:i resolved:i resolved_within_target:i target_days:i=14 avg_resolution_days")
def grievance_resolution_rate(values: Values) -> dict[str, object]:
    """Grievance closure rate and timeliness against target.

    A grievance mechanism workers trust resolves most cases and
    resolves them inside the stated target. Open backlog and late
    share are named separately: closing everything late is a
    different failure from closing nothing.
    """
    raised = values.positive_int("raised")
    resolved = _count(values, "resolved")
    within = _count(values, "resolved_within_target")
    target = values.positive_int("target_days")
    average_days = values.decimal("avg_resolution_days")
    if resolved > raised or within > resolved:
        raise out_of_range("resolved and within-target counts cannot exceed raised")
    if average_days < 0:
        raise out_of_range("avg_resolution_days must not be negative")
    closure = pct(Decimal(resolved), Decimal(raised))
    timely = pct(Decimal(within), Decimal(resolved)) if resolved else Decimal(0)
    return verdict_payload(
        "mechanism_healthy"
        if closure >= 90 and timely >= 80
        else "backlog_present"
        if closure < 70
        else "slow_resolution",
        open_grievances=raised - resolved,
        closure_rate_pct=closure,
        within_target_pct=timely,
        late_resolutions=resolved - within,
        avg_resolution_days=v.quantize(average_days),
        target_days=target,
    )


@C("lost_time_injuries:i hours_worked:i benchmark_rate=5")
def injury_frequency_rate(values: Values) -> dict[str, object]:
    """Lost-time injury frequency rate per million hours worked.

    LTIFR normalises injuries by exposure hours so factories of
    different sizes compare honestly. The stated benchmark is a
    parameter because buyer codes and insurers set different bars.
    """
    injuries = _count(values, "lost_time_injuries")
    hours = values.positive_int("hours_worked")
    benchmark = values.positive("benchmark_rate")
    rate = Decimal(injuries) * 1_000_000 / hours
    return verdict_payload(
        "within_benchmark" if rate <= benchmark else "above_benchmark",
        ltifr_per_million_hours=v.quantize(rate),
        benchmark_rate=v.quantize(benchmark),
        injuries_at_benchmark=v.quantize(benchmark * hours / 1_000_000),
        excess_injuries=v.quantize(
            max(Decimal(injuries) - benchmark * hours / 1_000_000, Decimal(0))
        ),
        hours_per_injury=v.quantize(Decimal(hours) / injuries) if injuries else None,
    )


@C("days_lost:i hours_worked:i lost_time_injuries:i")
def injury_severity_rate(values: Values) -> dict[str, object]:
    """Days lost per million hours and average days per injury.

    Frequency counts events; severity counts consequence. A low
    frequency with long absences is a different safety problem from
    frequent minor injuries, and the average days per injury states
    which.
    """
    days = _count(values, "days_lost")
    hours = values.positive_int("hours_worked")
    injuries = _count(values, "lost_time_injuries")
    if injuries == 0 and days > 0:
        raise out_of_range("days_lost without lost-time injuries is inconsistent")
    rate = Decimal(days) * 1_000_000 / hours
    average = Decimal(days) / injuries if injuries else Decimal(0)
    return verdict_payload(
        "severe" if average >= 30 else "moderate" if average >= 7 else "minor",
        severity_rate_per_million_hours=v.quantize(rate),
        avg_days_per_injury=v.quantize(average),
        days_lost=days,
        lost_time_injuries=injuries,
    )


@C("near_misses:i lost_time_injuries:i target_ratio=10")
def near_miss_reporting_ratio(values: Values) -> dict[str, object]:
    """Near-miss reports per lost-time injury against a target ratio.

    A healthy reporting culture surfaces many near misses for each
    injury. A ratio near zero usually means silence, not safety, so
    under-reporting is named as its own verdict.
    """
    near = _count(values, "near_misses")
    injuries = _count(values, "lost_time_injuries")
    target = values.positive("target_ratio")
    ratio = Decimal(near) / injuries if injuries else None
    return verdict_payload(
        "no_injuries_reported"
        if injuries == 0
        else "reporting_healthy"
        if ratio is not None and ratio >= target
        else "under_reporting",
        near_misses_per_injury=v.quantize(ratio) if ratio is not None else None,
        target_ratio=v.quantize(target),
        near_misses_needed_for_target=(max(ceil(target * injuries) - near, 0) if injuries else 0),
    )


@C("workers:i trained_workers:i training_hours")
def training_coverage_gap(values: Values) -> dict[str, object]:
    """Mandatory training coverage and hours per trained worker.

    Coverage is the auditable figure; hours per trained worker
    separates a toolbox talk from a programme. Untrained workers are
    counted, not averaged away.
    """
    workers = values.positive_int("workers")
    trained = _count(values, "trained_workers")
    hours = values.decimal("training_hours")
    if trained > workers:
        raise out_of_range("trained_workers cannot exceed workers")
    if hours < 0:
        raise out_of_range("training_hours must not be negative")
    coverage = pct(Decimal(trained), Decimal(workers))
    return verdict_payload(
        "full_coverage" if trained == workers else "coverage_gap",
        coverage_pct=coverage,
        untrained_workers=workers - trained,
        hours_per_trained_worker=v.quantize(hours / trained) if trained else None,
        hours_per_worker=v.quantize(hours / workers),
    )


@C("workers:i issued_ppe:i replacement_due:i")
def ppe_issue_compliance(values: Values) -> dict[str, object]:
    """PPE issued against headcount, with replacements overdue.

    Issue without replacement decays: gloves and masks past their
    service life are counted separately from never-issued, because
    the fixes differ.
    """
    workers = values.positive_int("workers")
    issued = _count(values, "issued_ppe")
    replacement = _count(values, "replacement_due")
    if issued > workers or replacement > issued:
        raise out_of_range("issued_ppe within workers and replacement_due within issued")
    effective = issued - replacement
    return verdict_payload(
        "ppe_compliant" if effective == workers else "ppe_gap",
        issued_pct=pct(Decimal(issued), Decimal(workers)),
        effective_coverage_pct=pct(Decimal(effective), Decimal(workers)),
        never_issued=workers - issued,
        replacement_due=replacement,
        workers_unprotected=workers - effective,
    )


@C("occupants:i evacuation_minutes target_minutes=3 exit_width_m")
def fire_drill_evacuation_margin(values: Values) -> dict[str, object]:
    """Evacuation time against target, with flow per metre of exit.

    Drill time is the outcome; occupants per metre of exit width
    states whether a slow drill is a behaviour problem or a building
    problem. Margin is signed so an overrun is never rounded away.
    """
    occupants = values.positive_int("occupants")
    minutes = values.positive("evacuation_minutes")
    target = values.positive("target_minutes")
    width = values.positive("exit_width_m")
    margin = target - minutes
    return verdict_payload(
        "within_target" if minutes <= target else "evacuation_overrun",
        evacuation_minutes=v.quantize(minutes),
        target_minutes=v.quantize(target),
        margin_minutes=v.quantize(margin),
        occupants_per_exit_metre=v.quantize(Decimal(occupants) / width),
        flow_occupants_per_minute=v.quantize(Decimal(occupants) / minutes),
        required_flow_per_minute=v.quantize(Decimal(occupants) / target),
    )


@C("findings:i closed:i closed_on_time:i overdue_critical:i")
def audit_finding_closure_rate(values: Values) -> dict[str, object]:
    """Audit finding closure, on-time share and critical overdues.

    Closure rate alone rewards closing easy findings. On-time share
    and overdue criticals are reported beside it, and any overdue
    critical fails the verdict however high closure runs.
    """
    findings = values.positive_int("findings")
    closed = _count(values, "closed")
    on_time = _count(values, "closed_on_time")
    overdue_critical = _count(values, "overdue_critical")
    if closed > findings or on_time > closed or overdue_critical > findings - closed:
        raise out_of_range("closure counts must nest inside findings")
    closure = pct(Decimal(closed), Decimal(findings))
    return verdict_payload(
        "critical_overdue"
        if overdue_critical
        else "closure_healthy"
        if closure >= 90
        else "closure_lagging",
        open_findings=findings - closed,
        closure_rate_pct=closure,
        on_time_pct=pct(Decimal(on_time), Decimal(closed)) if closed else Decimal(0),
        late_closures=closed - on_time,
        overdue_critical=overdue_critical,
    )


@C("payrolls:i on_time_payrolls:i workers:i avg_delay_days")
def wage_payment_timeliness(values: Values) -> dict[str, object]:
    """Payroll timeliness: on-time share and worker-days of delay.

    Late wages are a code finding and a retention risk. Worker-days
    of delay weights a late payroll by the headcount waiting on it,
    so a small factory late once does not read like a large one late
    every month.
    """
    payrolls = values.positive_int("payrolls")
    on_time = _count(values, "on_time_payrolls")
    workers = values.positive_int("workers")
    delay = values.decimal("avg_delay_days")
    if on_time > payrolls:
        raise out_of_range("on_time_payrolls cannot exceed payrolls")
    if delay < 0:
        raise out_of_range("avg_delay_days must not be negative")
    late = payrolls - on_time
    return verdict_payload(
        "paid_on_time" if late == 0 else "late_payment",
        on_time_pct=pct(Decimal(on_time), Decimal(payrolls)),
        late_payrolls=late,
        worker_days_of_delay=v.quantize(Decimal(late * workers) * delay),
        avg_delay_days=v.quantize(delay),
    )


@C("maternity_leavers:i returned:i retained_6_months:i")
def maternity_return_rate(values: Values) -> dict[str, object]:
    """Return from maternity leave and six-month retention after it.

    Return rate alone can hide exits in the months after return.
    Retention among returners is stated beside it, and the combined
    share of leavers still employed at six months is the figure a
    code audit should ask for.
    """
    leavers = values.positive_int("maternity_leavers")
    returned = _count(values, "returned")
    retained = _count(values, "retained_6_months")
    if returned > leavers or retained > returned:
        raise out_of_range("returned within leavers and retained within returned")
    return_rate = pct(Decimal(returned), Decimal(leavers))
    retention = pct(Decimal(retained), Decimal(returned)) if returned else Decimal(0)
    return verdict_payload(
        "return_healthy" if return_rate >= 80 and retention >= 80 else "return_gap",
        return_rate_pct=return_rate,
        retention_6_month_pct=retention,
        still_employed_pct=pct(Decimal(retained), Decimal(leavers)),
        not_returned=leavers - returned,
        left_within_6_months=returned - retained,
    )


SOCIAL_COMPLIANCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
