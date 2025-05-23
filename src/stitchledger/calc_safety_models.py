"""Safety arithmetic: injury frequency and severity, near-miss reporting, evacuation
margin, audit-finding closure."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range

C = grouped("quality")


@C("lost_time_injuries:i hours_worked:i benchmark_rate=5")
def injury_frequency_rate(values: Values) -> CalcResult:
    """Lost-time injury frequency rate per million hours worked.

    LTIFR normalises injuries by exposure hours so factories of
    different sizes compare honestly. The stated benchmark is a
    parameter because buyer codes and insurers set different bars.
    """
    injuries = values.nonnegative_int("lost_time_injuries")
    hours = values.positive_int("hours_worked")
    benchmark = values.positive("benchmark_rate")
    rate = Decimal(injuries) * 1_000_000 / hours
    return "within_benchmark" if rate <= benchmark else "above_benchmark", {
        "ltifr_per_million_hours": v.quantize(rate),
        "benchmark_rate": v.quantize(benchmark),
        "injuries_at_benchmark": v.quantize(benchmark * hours / 1_000_000),
        "excess_injuries": v.quantize(
            max(Decimal(injuries) - benchmark * hours / 1_000_000, Decimal(0))
        ),
        "hours_per_injury": v.quantize(Decimal(hours) / injuries) if injuries else None,
    }


@C("days_lost:i hours_worked:i lost_time_injuries:i")
def injury_severity_rate(values: Values) -> CalcResult:
    """Days lost per million hours and average days per injury.

    Frequency counts events; severity counts consequence. A low
    frequency with long absences is a different safety problem from
    frequent minor injuries, and the average days per injury states
    which.
    """
    days = values.nonnegative_int("days_lost")
    hours = values.positive_int("hours_worked")
    injuries = values.nonnegative_int("lost_time_injuries")
    if injuries == 0 and days > 0:
        raise out_of_range("days_lost without lost-time injuries is inconsistent")
    rate = Decimal(days) * 1_000_000 / hours
    average = Decimal(days) / injuries if injuries else Decimal(0)
    return "severe" if average >= 30 else "moderate" if average >= 7 else "minor", {
        "severity_rate_per_million_hours": v.quantize(rate),
        "avg_days_per_injury": v.quantize(average),
        "days_lost": days,
        "lost_time_injuries": injuries,
    }


@C("near_misses:i lost_time_injuries:i target_ratio=10")
def near_miss_reporting_ratio(values: Values) -> CalcResult:
    """Near-miss reports per lost-time injury against a target ratio.

    A healthy reporting culture surfaces many near misses for each
    injury. A ratio near zero usually means silence, not safety, so
    under-reporting is named as its own verdict.
    """
    near = values.nonnegative_int("near_misses")
    injuries = values.nonnegative_int("lost_time_injuries")
    target = values.positive("target_ratio")
    ratio = Decimal(near) / injuries if injuries else None
    return (
        "no_injuries_reported"
        if injuries == 0
        else "reporting_healthy"
        if ratio is not None and ratio >= target
        else "under_reporting"
    ), {
        "near_misses_per_injury": v.quantize(ratio) if ratio is not None else None,
        "target_ratio": v.quantize(target),
        "near_misses_needed_for_target": max(ceil(target * injuries) - near, 0) if injuries else 0,
    }


@C("occupants:i evacuation_minutes target_minutes=3 exit_width_m")
def fire_drill_evacuation_margin(values: Values) -> CalcResult:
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
    return "within_target" if minutes <= target else "evacuation_overrun", {
        "evacuation_minutes": v.quantize(minutes),
        "target_minutes": v.quantize(target),
        "margin_minutes": v.quantize(margin),
        "occupants_per_exit_metre": v.quantize(Decimal(occupants) / width),
        "flow_occupants_per_minute": v.quantize(Decimal(occupants) / minutes),
        "required_flow_per_minute": v.quantize(Decimal(occupants) / target),
    }


@C("findings:i closed:i closed_on_time:i overdue_critical:i")
def audit_finding_closure_rate(values: Values) -> CalcResult:
    """Audit finding closure, on-time share and critical overdues.

    Closure rate alone rewards closing easy findings. On-time share
    and overdue criticals are reported beside it, and any overdue
    critical fails the verdict however high closure runs.
    """
    findings = values.positive_int("findings")
    closed = values.nonnegative_int("closed")
    on_time = values.nonnegative_int("closed_on_time")
    overdue_critical = values.nonnegative_int("overdue_critical")
    if closed > findings or on_time > closed or overdue_critical > findings - closed:
        raise out_of_range("closure counts must nest inside findings")
    closure = pct(Decimal(closed), Decimal(findings))
    return (
        "critical_overdue"
        if overdue_critical
        else "closure_healthy"
        if closure >= 90
        else "closure_lagging"
    ), {
        "open_findings": findings - closed,
        "closure_rate_pct": closure,
        "on_time_pct": pct(Decimal(on_time), Decimal(closed)) if closed else Decimal(0),
        "late_closures": closed - on_time,
        "overdue_critical": overdue_critical,
    }


@C("reflective_area_m2 background_area_m2 required_reflective_m2")
def hivis_reflective_coverage(values: Values) -> CalcResult:
    """Reflective and background material areas against the class requirement."""
    reflective = values.positive("reflective_area_m2")
    background = values.positive("background_area_m2")
    required = values.positive("required_reflective_m2")
    return {
        "reflective_margin_m2": v.quantize(reflective - required, "0.01"),
        "reflective_share_pct": pct(reflective, reflective + background),
        "verdict": "hivis_covered" if reflective >= required else "hivis_short",
    }


@C("arc_rating_cal_cm2 incident_energy_cal_cm2")
def arc_flash_margin(values: Values) -> CalcResult:
    """Garment arc rating against calculated incident energy at working distance."""
    rating = values.positive("arc_rating_cal_cm2")
    incident = values.positive("incident_energy_cal_cm2")
    return {
        "margin_cal_cm2": v.quantize(rating - incident, "0.1"),
        "headroom_pct": pct(rating - incident, incident),
        "verdict": "arc_protected" if rating >= incident else "arc_underrated",
    }


@C("char_length_mm limit_mm afterflame_seconds:i")
def flame_char_assessment(values: Values) -> CalcResult:
    """Char length and afterflame against the flame-spread limit."""
    char = values.decimal("char_length_mm")
    limit = values.positive("limit_mm")
    afterflame = values.nonnegative_int("afterflame_seconds")
    return {
        "char_margin_mm": v.quantize(limit - char, "0.1"),
        "afterflame_seconds": afterflame,
        "verdict": "flame_held" if char <= limit and afterflame <= 2 else "flame_failed",
    }


@C("abrasion_cycles:i required_cycles:i mass_loss_mg")
def abrasion_endurance(values: Values) -> CalcResult:
    """Abrasion cycles survived against requirement, with mass loss rate."""
    cycles = values.positive_int("abrasion_cycles")
    required = values.positive_int("required_cycles")
    loss = values.decimal("mass_loss_mg")
    return {
        "cycle_margin": cycles - required,
        "loss_per_1000_cycles_mg": v.quantize(loss * 1000 / cycles, "0.01"),
        "verdict": "abrasion_held" if cycles >= required else "abrasion_worn",
    }


@C("tear_force_n required_force_n specimen_width_mm")
def tear_strength_margin(values: Values) -> CalcResult:
    """Tear force against requirement, normalised per specimen width."""
    force = values.positive("tear_force_n")
    required = values.positive("required_force_n")
    width = values.positive("specimen_width_mm")
    return {
        "margin_n": v.quantize(force - required, "0.1"),
        "force_per_mm": v.quantize(force / width, "0.01"),
        "verdict": "tear_held" if force >= required else "tear_weak",
    }


@C("breakthrough_minutes:i required_minutes:i permeation_rate")
def chemical_breakthrough(values: Values) -> CalcResult:
    """Chemical breakthrough time against requirement at the permeation rate."""
    breakthrough = values.positive_int("breakthrough_minutes")
    required = values.positive_int("required_minutes")
    rate = values.decimal("permeation_rate")
    return {
        "margin_minutes": breakthrough - required,
        "permeation_rate": v.quantize(rate, "0.001"),
        "verdict": "chemical_held" if breakthrough >= required else "chemical_breached",
    }


@C("cut_force_n level_threshold_n")
def cut_resistance_level(values: Values) -> CalcResult:
    """Cut force against the next protection-level threshold."""
    force = values.positive("cut_force_n")
    threshold = values.positive("level_threshold_n")
    return {
        "margin_n": v.quantize(force - threshold, "0.1"),
        "level_ratio": v.quantize(force / threshold, "0.001"),
        "verdict": "cut_level_held" if force >= threshold else "cut_level_short",
    }


@C("resistivity_log10_ohm limit_log10_ohm")
def antistatic_resistivity(values: Values) -> CalcResult:
    """Surface resistivity against the electrostatic-dissipative limit."""
    resistivity = values.positive("resistivity_log10_ohm")
    limit = values.positive("limit_log10_ohm")
    return {
        "decades_below_limit": v.quantize(limit - resistivity, "0.01"),
        "verdict": "antistatic_held" if resistivity <= limit else "antistatic_failed",
    }


SAFETY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
