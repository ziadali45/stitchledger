"""Upkeep arithmetic: preventive compliance, breakdown response, availability, needle
cadence, lubrication."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("planning")

# Sensible heat of water, kJ per kg per degree C.


def _count(values: Values, name: str) -> int:
    value = values.integer(name)
    if value < 0:
        raise out_of_range(f"{name} must not be negative", field=name)
    return value


WATER_KJ_PER_KG_C = Decimal("4.186")


KJ_PER_KWH = Decimal(3600)


@C("scheduled:i completed:i overdue:i")
def preventive_maintenance_compliance(values: Values) -> dict[str, object]:
    """Preventive jobs completed against schedule, with overdue named.

    Completion rate alone can hide a tail of old overdue jobs while
    new ones close on time, so overdue count fails the verdict
    separately from the rate.
    """
    scheduled = values.positive_int("scheduled")
    completed = _count(values, "completed")
    overdue = _count(values, "overdue")
    if completed > scheduled or overdue > scheduled - completed:
        raise out_of_range("completed and overdue must nest inside scheduled")
    rate = pct(Decimal(completed), Decimal(scheduled))
    return verdict_payload(
        "overdue_present" if overdue else "compliant" if rate >= 95 else "compliance_lagging",
        completion_rate_pct=rate,
        open_jobs=scheduled - completed,
        overdue_jobs=overdue,
        on_schedule_jobs=scheduled - completed - overdue,
    )


@C("breakdowns:i total_response_minutes total_repair_minutes target_response_minutes=30")
def breakdown_response_time(values: Values) -> dict[str, object]:
    """Mean breakdown response and repair time against response target.

    Response is time to a mechanic at the machine; repair is time to
    running again. Averaging them together hides whether downtime is
    a staffing problem or a spares problem.
    """
    breakdowns = values.positive_int("breakdowns")
    response = values.decimal("total_response_minutes")
    repair = values.decimal("total_repair_minutes")
    target = values.positive("target_response_minutes")
    if response < 0 or repair < 0:
        raise out_of_range("response and repair minutes must not be negative")
    mean_response = response / breakdowns
    mean_repair = repair / breakdowns
    return verdict_payload(
        "response_within_target" if mean_response <= target else "response_slow",
        mean_response_minutes=v.quantize(mean_response),
        mean_repair_minutes=v.quantize(mean_repair),
        mean_total_downtime_minutes=v.quantize(mean_response + mean_repair),
        response_share_pct=(pct(response, response + repair) if response + repair else Decimal(0)),
        target_response_minutes=v.quantize(target),
    )


@C("planned_minutes:i unplanned_stop_minutes:i planned_stop_minutes:i=0")
def machine_availability(values: Values) -> dict[str, object]:
    """Availability on loading time: operating over planned-minus-planned-stops.

    Planned stops (changeover, scheduled maintenance) leave the
    denominator; unplanned stops are the loss availability measures.
    Mixing them flatters a line that stops often by plan.
    """
    planned = values.positive_int("planned_minutes")
    unplanned = _count(values, "unplanned_stop_minutes")
    planned_stops = _count(values, "planned_stop_minutes")
    loading = planned - planned_stops
    if loading <= 0 or unplanned > loading:
        raise out_of_range("stops must leave positive loading time")
    operating = loading - unplanned
    availability = pct(Decimal(operating), Decimal(loading))
    return verdict_payload(
        "high_availability"
        if availability >= 90
        else "availability_watch"
        if availability >= 75
        else "low_availability",
        loading_minutes=loading,
        operating_minutes=operating,
        availability_pct=availability,
        unplanned_loss_pct=pct(Decimal(unplanned), Decimal(loading)),
    )


@C(
    "machines:i needles_per_machine:i=1 change_interval_hours:i "
    "operating_hours:i needle_cost_cents:i change_minutes"
)
def needle_change_cost(values: Values) -> dict[str, object]:
    """Needle replacements, cost and changeover minutes in a period.

    Replacements fall at each interval boundary inside the period;
    the initial fit is not a replacement. Cost and stopped minutes
    together price a shorter interval honestly against breakage.
    """
    machines = values.positive_int("machines")
    per_machine = values.positive_int("needles_per_machine")
    interval = values.positive_int("change_interval_hours")
    hours = values.positive_int("operating_hours")
    needle_cost = values.positive_int("needle_cost_cents")
    change_minutes = values.positive("change_minutes")
    replacements_each = (hours - 1) // interval if hours > 1 else 0
    replacements = machines * per_machine * replacements_each
    return verdict_payload(
        "needle_plan_costed",
        replacements_per_machine=replacements_each,
        total_replacements=replacements,
        needle_cost_cents=replacements * needle_cost,
        changeover_minutes=v.quantize(Decimal(replacements) * change_minutes, "0.1"),
        needles_consumed_including_initial=replacements + machines * per_machine,
    )


@C("points:i serviced_on_time:i overdue:i lubricant_ml_per_point cost_cents_per_litre:i")
def lubrication_compliance(values: Values) -> dict[str, object]:
    """Lubrication points serviced on time, volume and cost per round.

    Missed lubrication is invisible until bearings fail. Coverage
    states the discipline; lubricant volume and cost per round show
    the consumable is rarely the reason to skip it.
    """
    points = values.positive_int("points")
    serviced = _count(values, "serviced_on_time")
    overdue = _count(values, "overdue")
    ml_each = values.positive("lubricant_ml_per_point")
    cost_per_litre = values.positive_int("cost_cents_per_litre")
    if serviced > points or overdue > points - serviced:
        raise out_of_range("serviced and overdue must nest inside points")
    coverage = pct(Decimal(serviced), Decimal(points))
    volume_litres = Decimal(points) * ml_each / 1000
    return verdict_payload(
        "lubrication_overdue"
        if overdue
        else "lubrication_compliant"
        if coverage >= 95
        else "lubrication_lagging",
        coverage_pct=coverage,
        unserviced_points=points - serviced,
        overdue_points=overdue,
        lubricant_litres_per_round=v.quantize(volume_litres, "0.001"),
        cost_cents_per_round=ceil(volume_litres * cost_per_litre),
    )


UPKEEP_MODEL_CALCS: tuple[Calc, ...] = C.calcs
