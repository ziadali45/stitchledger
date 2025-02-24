"""Workplace arithmetic: living wage, overtime and rest caps, grievance, training, PPE,
wage timeliness, maternity return."""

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


WORKPLACE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
