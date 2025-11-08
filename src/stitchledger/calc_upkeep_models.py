"""Upkeep arithmetic: preventive compliance, breakdown response, availability, needle
cadence, lubrication."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped

C = grouped("planning")

# Sensible heat of water, kJ per kg per degree C.


@C(
    "machines:i needles_per_machine:i=1 change_interval_hours:i "
    "operating_hours:i needle_cost_cents:i change_minutes"
)
def needle_change_cost(values: Values) -> CalcResult:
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
    return "needle_plan_costed", {
        "replacements_per_machine": replacements_each,
        "total_replacements": replacements,
        "needle_cost_cents": replacements * needle_cost,
        "changeover_minutes": v.quantize(Decimal(replacements) * change_minutes, "0.1"),
        "needles_consumed_including_initial": replacements + machines * per_machine,
    }


C.models(
    "breakdown-response-time|breakdowns:i total_response_minutes total_repair_minutes "
    "target_response_minutes=30|breakdowns:positive_int:breakdowns,"
    "response:decimal:total_response_minutes,repair:decimal:total_repair_minutes,"
    "target:positive:target_response_minutes|!2:out_of_range:response and repair minutes must "
    "not be negative:response < 0 or repair < 0;mean_response=response / breakdowns;"
    "mean_repair=repair / breakdowns|response_within_target response_slow mean_response <= "
    "target|mean_response_minutes=v.quantize(mean_response);"
    "mean_repair_minutes=v.quantize(mean_repair);"
    "mean_total_downtime_minutes=v.quantize(mean_response + mean_repair);"
    "response_share_pct=pct(response, response + repair) if response + repair else Decimal(0);"
    "target_response_minutes=v.quantize(target)|Mean breakdown response and repair time "
    "against response target.~Response is time to a mechanic at the machine, repair is time to "
    "running again. Averaging them together hides whether downtime is a staffing problem or a "
    "spares problem."
)


C.models(
    "preventive-maintenance-compliance|scheduled:i completed:i overdue:i|"
    "scheduled:positive_int:scheduled,completed:nonnegative_int:completed,"
    "overdue:nonnegative_int:overdue|!2:out_of_range:completed and overdue must nest inside "
    "scheduled::completed > scheduled or overdue > scheduled - completed;"
    "rate=pct(Decimal(completed), Decimal(scheduled))|='overdue_present' if overdue else "
    "'compliant' if rate >= 95 else 'compliance_lagging'|completion_rate_pct=rate;"
    "open_jobs=scheduled - completed;overdue_jobs=overdue;on_schedule_jobs=scheduled - "
    "completed - overdue|Preventive jobs completed against schedule, with overdue "
    "named.~Completion rate alone can hide a tail of old overdue jobs while new ones close on "
    "time, so overdue count fails the verdict separately from the rate.",
    "machine-availability|planned_minutes:i unplanned_stop_minutes:i planned_stop_minutes:i=0|"
    "planned:positive_int:planned_minutes,unplanned:nonnegative_int:unplanned_stop_minutes,"
    "planned_stops:nonnegative_int:planned_stop_minutes|loading=planned - planned_stops;"
    "!2:out_of_range:stops must leave positive loading time::loading <= 0 or unplanned > "
    "loading;operating=loading - unplanned;availability=pct(Decimal(operating), "
    "Decimal(loading))|='high_availability' if availability >= 90 else 'availability_watch' if "
    "availability >= 75 else 'low_availability'|loading_minutes=loading;"
    "operating_minutes=operating;availability_pct=availability;"
    "unplanned_loss_pct=pct(Decimal(unplanned), Decimal(loading))|Availability on loading "
    "time: operating over planned-minus-planned-stops.~Planned stops (changeover, scheduled "
    "maintenance) leave the denominator, unplanned stops are the loss availability measures. "
    "Mixing them flatters a line that stops often by plan.",
    "lubrication-compliance|points:i serviced_on_time:i overdue:i lubricant_ml_per_point "
    "cost_cents_per_litre:i|points:positive_int:points,"
    "serviced:nonnegative_int:serviced_on_time,overdue:nonnegative_int:overdue,"
    "ml_each:positive:lubricant_ml_per_point,cost_per_litre:positive_int:cost_cents_per_litre|"
    "!2:out_of_range:serviced and overdue must nest inside points::serviced > points or "
    "overdue > points - serviced;coverage=pct(Decimal(serviced), Decimal(points));"
    "volume_litres=Decimal(points) * ml_each / 1000|='lubrication_overdue' if overdue else "
    "'lubrication_compliant' if coverage >= 95 else 'lubrication_lagging'|"
    "coverage_pct=coverage;unserviced_points=points - serviced;overdue_points=overdue;"
    "lubricant_litres_per_round=v.quantize(volume_litres, '0.001');"
    "cost_cents_per_round=ceil(volume_litres * cost_per_litre)|Lubrication points serviced on "
    "time, volume and cost per round.~Missed lubrication is invisible until bearings fail. "
    "Coverage states the discipline, lubricant volume and cost per round show the consumable "
    "is rarely the reason to skip it.",
)

UPKEEP_MODEL_CALCS: tuple[Calc, ...] = C.calcs
