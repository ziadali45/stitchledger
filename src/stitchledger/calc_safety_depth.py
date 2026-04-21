"""Safety depth: incident trend, action ageing, PPE and guard cover.

A single frequency rate hides direction, and a closure count hides
age. These models state period lists or counts and answer in exact
Decimal rates per hundred thousand hours, days or percents, with
the verdict threshold declared beside the arithmetic it judges.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, ceil, paired_lengths, pct
from stitchledger.engine import quality as C
from stitchledger.errors import out_of_range


@C("incidents:t hours_worked:t")
def incident_rate_trend(values: Values) -> CalcResult:
    """Incident rate per period and whether it is actually falling.

    Rates divide by hours worked in each period, so a quiet month
    with half the floor running cannot claim improvement; first
    and last period rates state the trend the total rate conceals.
    """
    incidents = values.int_list("incidents")
    hours = values.decimal_list("hours_worked")
    periods = paired_lengths(incidents, hours, "incidents/hours_worked")
    if periods < 2:
        raise out_of_range("at least two periods are needed", field="incidents")
    if any(entry <= 0 for entry in hours):
        raise out_of_range("hours_worked entries must be positive", field="hours_worked")
    rates = [
        Decimal(count) * 100_000 / worked
        for count, worked in zip(incidents, hours, strict=True)
    ]
    total_rate = Decimal(sum(incidents)) * 100_000 / sum(hours, Decimal(0))
    change = (
        pct(rates[-1] - rates[0], rates[0]) if rates[0] > 0 else Decimal("0.00")
    )
    if rates[-1] > rates[0]:
        verdict = "incidents_rising"
    elif rates[-1] < rates[0]:
        verdict = "incidents_falling"
    else:
        verdict = "incidents_flat"
    return verdict, { "periods": periods,
        "total_incidents": sum(incidents),
        "total_rate_per_100k_hours": v.quantize(total_rate),
        "first_period_rate": v.quantize(rates[0]),
        "last_period_rate": v.quantize(rates[-1]),
        "worst_period_rate": v.quantize(max(rates)),
        "rate_change_pct": change,
    }


@C("open_days:t target_days:i")
def corrective_action_ageing(values: Values) -> CalcResult:
    """Age of open corrective actions against their target age.

    The mean age flatters a backlog with one ancient action, so
    the oldest, the share past target and the total overdue days
    are stated together before anyone calls the queue controlled.
    """
    ages = values.int_list("open_days")
    target = values.positive_int("target_days")
    over = [age - target for age in ages if age > target]
    over_share = pct(Decimal(len(over)), Decimal(len(ages)))
    if not over:
        verdict = "actions_within_target"
    elif over_share >= 50:
        verdict = "actions_ageing_badly"
    else:
        verdict = "actions_ageing"
    return verdict, { "open_actions": len(ages),
        "mean_age_days": v.quantize(Decimal(sum(ages)) / len(ages)),
        "oldest_age_days": max(ages),
        "actions_over_target": len(over),
        "over_target_share_pct": over_share,
        "total_overdue_days": sum(over),
    }


@C("stock_units:i weekly_issue:i lead_days:i safety_days:i=7")
def ppe_stock_cover(values: Values) -> CalcResult:
    """PPE stock cover against issue rate, lead time and safety days.

    Cover is judged after reserving the safety days, so stock
    that only lasts until the delivery lands reads tight; the
    reorder point is stated in units the store can count.
    """
    stock = values.nonnegative_int("stock_units")
    weekly = values.positive_int("weekly_issue")
    lead = values.nonnegative_int("lead_days")
    safety = values.nonnegative_int("safety_days")
    daily_issue = Decimal(weekly) / 7
    cover_days = Decimal(stock) / daily_issue
    reorder_point = ceil(daily_issue * (lead + safety))
    if stock < reorder_point:
        verdict = "ppe_reorder_now"
    elif cover_days <= lead + safety + 7:
        verdict = "ppe_cover_tight"
    else:
        verdict = "ppe_cover_held"
    return verdict, { "stock_units": stock,
        "daily_issue": v.quantize(daily_issue),
        "cover_days": v.quantize(cover_days),
        "reorder_point_units": reorder_point,
        "units_above_reorder": stock - reorder_point,
        "lead_plus_safety_days": lead + safety,
    }


@C("guards_total:i inspected:i overdue:i inspectors:i per_inspector_day:i")
def guard_inspection_backlog(values: Values) -> CalcResult:
    """Machine-guard inspection backlog and days to clear it.

    Overdue guards are a subset of the uninspected, never an
    extra pile; clearance days round up because a part day of
    inspection still keeps a guard out of service.
    """
    total = values.positive_int("guards_total")
    inspected = values.nonnegative_int("inspected")
    overdue = values.nonnegative_int("overdue")
    inspectors = values.positive_int("inspectors")
    daily_each = values.positive_int("per_inspector_day")
    if inspected + overdue > total:
        raise out_of_range("inspected plus overdue exceeds guards_total", field="overdue")
    backlog = total - inspected
    clear_days = ceil(Decimal(backlog) / (inspectors * daily_each)) if backlog else 0
    if overdue == 0:
        verdict = "guards_current"
    elif clear_days <= 5:
        verdict = "guards_catchable"
    else:
        verdict = "guards_backlogged"
    return verdict, { "guards_total": total,
        "inspected": inspected,
        "inspection_pct": pct(Decimal(inspected), Decimal(total)),
        "backlog": backlog,
        "overdue": overdue,
        "clearance_days": clear_days,
        "daily_capacity": inspectors * daily_each,
    }


@C("concentrations:t limits:t")
def exposure_quotient_sum(values: Values) -> CalcResult:
    """Combined exposure quotients against each substance limit.

    Substances below their own limit can still add up past one
    combined quotient; the worst single quotient and the count
    over limit are stated beside the sum so neither hides.
    """
    concentrations = values.decimal_list("concentrations")
    limits = values.decimal_list("limits")
    substances = paired_lengths(concentrations, limits, "concentrations/limits")
    if any(limit <= 0 for limit in limits):
        raise out_of_range("limits entries must be positive", field="limits")
    quotients = [
        level / limit
        for level, limit in zip(concentrations, limits, strict=True)
    ]
    combined = sum(quotients, Decimal(0))
    over = sum(1 for quotient in quotients if quotient > 1)
    if over:
        verdict = "exposure_over_limit"
    elif combined > 1:
        verdict = "exposure_combined_high"
    else:
        verdict = "exposure_within_limits"
    return verdict, { "substances": substances,
        "combined_quotient": v.quantize(combined, "0.0001"),
        "worst_quotient": v.quantize(max(quotients), "0.0001"),
        "worst_substance": quotients.index(max(quotients)) + 1,
        "substances_over_limit": over,
        "mean_quotient": v.quantize(combined / substances, "0.0001"),
    }



@C("machines:i tested:i interval_days:i days_since_test:i")
def machine_stop_test_cover(values: Values) -> CalcResult:
    """Emergency-stop test coverage against the test interval.

    Coverage and recency are judged together: every machine
    tested once, long past the interval, is not cover, and the
    untested count states the exposure the percentage smooths.
    """
    machines = values.positive_int("machines")
    tested = values.nonnegative_int("tested")
    interval = values.positive_int("interval_days")
    since = values.nonnegative_int("days_since_test")
    if tested > machines:
        raise out_of_range("tested cannot exceed machines", field="tested")
    overdue_days = max(since - interval, 0)
    if tested < machines and overdue_days:
        verdict = "stop_tests_overdue"
    elif tested < machines:
        verdict = "stop_tests_partial"
    elif overdue_days:
        verdict = "stop_tests_stale"
    else:
        verdict = "stop_tests_current"
    return verdict, { "machines": machines,
        "tested": tested,
        "untested": machines - tested,
        "test_coverage_pct": pct(Decimal(tested), Decimal(machines)),
        "days_since_test": since,
        "overdue_days": overdue_days,
        "next_test_in_days": max(interval - since, 0),
    }


@C("floor_area_m2 area_per_unit_m2 extinguishers:i")
def extinguisher_area_cover(values: Values) -> CalcResult:
    """Extinguishers required by floor area against those mounted.

    Required units round up, because the last part-area still
    needs its own unit within reach; the actual area each mounted
    unit must cover states how thin the present spread is.
    """
    area = values.positive("floor_area_m2")
    per_unit = values.positive("area_per_unit_m2")
    mounted = values.nonnegative_int("extinguishers")
    required = ceil(area / per_unit)
    shortfall = max(required - mounted, 0)
    if shortfall:
        verdict = "extinguishers_short"
    elif mounted == required:
        verdict = "extinguishers_exact"
    else:
        verdict = "extinguishers_covered"
    return verdict, { "floor_area_m2": v.quantize(area),
        "required_extinguishers": required,
        "mounted_extinguishers": mounted,
        "shortfall": shortfall,
        "actual_area_per_unit_m2": (
            v.quantize(area / mounted) if mounted else v.quantize(area)
        ),
        "cover_pct": pct(Decimal(mounted), Decimal(required)),
    }


@C("expiring_by_month:t trainers:i seats_per_month:i")
def safety_training_expiry_wave(values: Values) -> CalcResult:
    """Safety-training expiries by month against trainer capacity.

    Expiries bunch after an intake; months where the wave beats
    seat capacity are counted before the lapse happens, and the
    peak month is named so sessions can move earlier.
    """
    expiring = values.int_list("expiring_by_month")
    trainers = values.positive_int("trainers")
    seats = values.positive_int("seats_per_month")
    capacity = trainers * seats
    peak = max(expiring)
    over = sum(1 for count in expiring if count > capacity)
    if over == 0:
        verdict = "expiry_wave_covered"
    elif over == 1:
        verdict = "expiry_wave_peak"
    else:
        verdict = "expiry_wave_over_capacity"
    return verdict, { "months": len(expiring),
        "total_expiring": sum(expiring),
        "monthly_capacity": capacity,
        "peak_expiring": peak,
        "peak_month": expiring.index(peak) + 1,
        "months_over_capacity": over,
        "peak_shortfall": max(peak - capacity, 0),
    }


@C("aisle_widths_cm:t minimum_cm")
def aisle_clearance_audit(values: Values) -> CalcResult:
    """Measured aisle widths against the stated minimum clearance.

    The narrowest aisle governs evacuation and trolley movement,
    not the average; widths below minimum are counted with the
    worst shortfall so one blocked pinch point cannot hide.
    """
    widths = values.decimal_list("aisle_widths_cm")
    minimum = values.positive("minimum_cm")
    if any(width <= 0 for width in widths):
        raise out_of_range("aisle_widths_cm entries must be positive", field="aisle_widths_cm")
    narrowest = min(widths)
    below = [width for width in widths if width < minimum]
    if not below:
        verdict = "aisles_clear"
    elif len(below) == 1:
        verdict = "aisle_pinch_point"
    else:
        verdict = "aisles_constricted"
    return verdict, { "aisles_measured": len(widths),
        "minimum_cm": v.quantize(minimum),
        "narrowest_cm": v.quantize(narrowest),
        "mean_width_cm": v.quantize(sum(widths, Decimal(0)) / len(widths)),
        "aisles_below_minimum": len(below),
        "worst_shortfall_cm": v.quantize(minimum - narrowest) if below else Decimal("0.00"),
        "below_share_pct": pct(Decimal(len(below)), Decimal(len(widths))),
    }


@C("machines:i lock_sets:i locks_per_machine:i")
def lockout_set_cover(values: Values) -> CalcResult:
    """Lockout sets held against machines needing isolation.

    A machine under maintenance needs its full lock count, not a
    share of one; sets required round up per machine and the
    machines that could not be isolated at once are stated.
    """
    machines = values.positive_int("machines")
    sets = values.nonnegative_int("lock_sets")
    per_machine = values.positive_int("locks_per_machine")
    locks_needed = machines * per_machine
    isolatable = sets // per_machine
    if sets >= locks_needed:
        verdict = "lockout_covered"
    elif isolatable * 2 >= machines:
        verdict = "lockout_partial"
    else:
        verdict = "lockout_short"
    return verdict, { "machines": machines,
        "locks_needed": locks_needed,
        "lock_sets_held": sets,
        "lock_shortfall": max(locks_needed - sets, 0),
        "machines_isolatable_at_once": min(isolatable, machines),
        "cover_pct": pct(Decimal(sets), Decimal(locks_needed)),
    }


SAFETY_DEPTH_CALCS = calcs_from(__name__)
