"""Safety arithmetic: injury frequency and severity, near-miss reporting, evacuation
margin, audit-finding closure."""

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


SAFETY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
