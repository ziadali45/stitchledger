"""Capacity-model arithmetic: queues, flow laws and staffing buffers.

Line capacity is usually quoted as a single pieces-per-day number;
these calculators expose the queueing and variability behind it, so
a plan that only works at one hundred percent utilisation is named
as such before orders are promised against it.
"""

from __future__ import annotations

import math
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, bp_frac, grouped, pct, positive, positive_int
from stitchledger.errors import unusable

C = grouped("planning")


@C("arrivals_per_hour service_minutes")
def mm1_queue(values: Values) -> dict[str, object]:
    """Single-server queue at a bottleneck operation or inspection point.

    Mean waiting time grows with utilisation over one-minus-utilisation,
    so a station planned at ninety percent already queues nine service
    times on average. Utilisation at or above one refuses outright.
    """
    arrivals = positive(values, "arrivals_per_hour")
    service = positive(values, "service_minutes")
    utilisation = arrivals * service / Decimal(60)
    if utilisation >= 1:
        raise unusable(
            "queue_unstable",
            f"arrivals {arrivals}/hour exceed one server at {service} minutes each",
        )
    mean_wait = utilisation / (1 - utilisation) * service
    mean_system = service / (1 - utilisation)
    mean_queue = arrivals * mean_wait / Decimal(60)
    return {
        "utilisation_pct": pct(utilisation, Decimal(1)),
        "mean_wait_minutes": v.quantize(mean_wait),
        "mean_time_in_system_minutes": v.quantize(mean_system),
        "mean_queue_length": v.quantize(mean_queue, "0.0001"),
        "verdict": "queue_risk" if utilisation > Decimal("0.85") else "queue_ok",
    }


@C("wip_pieces throughput_per_day stated_lead_days")
def littles_law_check(values: Values) -> dict[str, object]:
    """Little's-law audit of a stated lead time against WIP and output.

    Work in progress divided by daily throughput is the lead time the
    floor is actually delivering; a stated lead time far below it
    means the plan promises flow the current WIP cannot support.
    """
    wip = positive(values, "wip_pieces")
    throughput = positive(values, "throughput_per_day")
    stated = positive(values, "stated_lead_days")
    implied = wip / throughput
    gap = implied - stated
    return {
        "implied_lead_days": v.quantize(implied),
        "stated_lead_days": v.quantize(stated),
        "gap_days": v.quantize(gap),
        "wip_for_stated_lead": v.quantize(throughput * stated),
        "wip_excess_pieces": v.quantize(wip - throughput * stated),
        "verdict": "lead_time_understated" if gap > stated / 10 else "lead_time_honest",
    }


@C("operators:i shift_minutes:i shifts:i days_per_week:i efficiency_bp:bp smv_minutes")
def shift_pattern_capacity(values: Values) -> dict[str, object]:
    """Weekly pieces from a shift pattern at stated efficiency and SMV.

    Available minutes are operators times shift length times shifts
    and days, discounted by efficiency; dividing by garment SMV gives
    the honest weekly output a second shift or a sixth day buys.
    """
    operators = positive_int(values, "operators")
    shift_minutes = positive_int(values, "shift_minutes")
    shifts = positive_int(values, "shifts")
    days = positive_int(values, "days_per_week")
    if shifts > 3 or days > 7:
        raise unusable("out_of_range", "shifts must be 1-3 and days_per_week 1-7")
    efficiency = bp_frac(values, "efficiency_bp")
    if efficiency <= 0 or efficiency > 1:
        raise unusable("out_of_range", "efficiency_bp must be between 1 and 10000")
    smv = positive(values, "smv_minutes")
    attended = Decimal(operators * shift_minutes * shifts * days)
    earned = attended * efficiency
    pieces = earned / smv
    return {
        "attended_minutes_week": int(attended),
        "earned_minutes_week": v.quantize(earned),
        "pieces_per_week": v.quantize(pieces),
        "pieces_per_day": v.quantize(pieces / days),
        "pieces_per_operator_day": v.quantize(pieces / days / operators),
        "verdict": "two_shift" if shifts >= 2 else "single_shift",
    }


@C("first_unit_minutes learning_bp:bp units:i")
def learning_adjusted_output(values: Values) -> dict[str, object]:
    """Cumulative time for a run under a stated learning rate.

    Unit time falls by the learning rate at every doubling of
    cumulative output; integrating the power curve prices a new
    style's first order honestly instead of at mature SMV, which is
    where first-order margins usually leak.
    """
    first = positive(values, "first_unit_minutes")
    learning = bp_frac(values, "learning_bp")
    if not 0 < learning <= 1:
        raise unusable("out_of_range", "learning_bp must be between 1 and 10000")
    units = positive_int(values, "units")
    exponent = math.log(float(learning)) / math.log(2) if learning < 1 else 0.0
    if exponent == 0:
        total = first * units
        last_unit = first
    else:
        total = Decimal(str(float(first) * units ** (1 + exponent) / (1 + exponent)))
        last_unit = Decimal(str(float(first) * units**exponent))
    mature_total = last_unit * units
    return {
        "units": units,
        "learning_exponent": v.quantize(Decimal(str(exponent)), "0.0001"),
        "last_unit_minutes": v.quantize(last_unit, "0.0001"),
        "cumulative_minutes": v.quantize(total),
        "average_minutes": v.quantize(total / units, "0.0001"),
        "learning_premium_minutes": v.quantize(total - mature_total),
        "verdict": "learning_costly" if total > mature_total * Decimal("1.1") else "near_mature",
    }


CAPACITY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
