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
from stitchledger.engine import Calc, Values, bp_frac, ceil, grouped, pct, positive, positive_int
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
    littles_law_gap = implied - stated
    return {
        "implied_lead_days": v.quantize(implied),
        "stated_lead_days": v.quantize(stated),
        "gap_days": v.quantize(littles_law_gap),
        "wip_for_stated_lead": v.quantize(throughput * stated),
        "wip_excess_pieces": v.quantize(wip - throughput * stated),
        "verdict": "lead_time_understated" if littles_law_gap > stated / 10 else "lead_time_honest",
    }


@C("operators:i shift_minutes:i shifts:i days_per_week:i efficiency_bp:bp smv_minutes")
def shift_pattern_capacity(values: Values) -> dict[str, object]:
    """Weekly pieces from a shift pattern at stated efficiency and SMV.

    Available minutes are operators times shift length times shifts
    and days, discounted by efficiency; dividing by garment SMV gives
    the honest weekly output a second shift or a sixth day buys.
    """
    shift_pattern_operators = positive_int(values, "operators")
    shift_minutes = positive_int(values, "shift_minutes")
    shifts = positive_int(values, "shifts")
    shift_pattern_days = positive_int(values, "days_per_week")
    if shifts > 3 or shift_pattern_days > 7:
        raise unusable("out_of_range", "shifts must be 1-3 and days_per_week 1-7")
    efficiency = bp_frac(values, "efficiency_bp")
    if efficiency <= 0 or efficiency > 1:
        raise unusable("out_of_range", "efficiency_bp must be between 1 and 10000")
    smv = positive(values, "smv_minutes")
    attended = Decimal(shift_pattern_operators * shift_minutes * shifts * shift_pattern_days)
    earned = attended * efficiency
    shift_pattern_pieces = earned / smv
    return {
        "attended_minutes_week": int(attended),
        "earned_minutes_week": v.quantize(earned),
        "pieces_per_week": v.quantize(shift_pattern_pieces),
        "pieces_per_day": v.quantize(shift_pattern_pieces / shift_pattern_days),
        "pieces_per_operator_day": v.quantize(
            shift_pattern_pieces / shift_pattern_days / shift_pattern_operators
        ),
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
        learning_adjusted_total = first * units
        last_unit = first
    else:
        learning_adjusted_total = Decimal(
            str(float(first) * units ** (1 + exponent) / (1 + exponent))
        )
        last_unit = Decimal(str(float(first) * units**exponent))
    mature_total = last_unit * units
    return {
        "units": units,
        "learning_exponent": v.quantize(Decimal(str(exponent)), "0.0001"),
        "last_unit_minutes": v.quantize(last_unit, "0.0001"),
        "cumulative_minutes": v.quantize(learning_adjusted_total),
        "average_minutes": v.quantize(learning_adjusted_total / units, "0.0001"),
        "learning_premium_minutes": v.quantize(learning_adjusted_total - mature_total),
        "verdict": "learning_costly"
        if learning_adjusted_total > mature_total * Decimal("1.1")
        else "near_mature",
    }


@C("operators_needed:i absenteeism_bp:bp service_bp:bp=9500")
def absenteeism_staffing_buffer(values: Values) -> dict[str, object]:
    """Operators to roster so attendance covers the line on most days.

    Attendance is binomial; the roster size is the smallest whose
    probability of at least the needed operators attending reaches
    the stated service level. Planning to the mean absence rate
    leaves the line short roughly half of all days.
    """
    needed = positive_int(values, "operators_needed")
    absence = bp_frac(values, "absenteeism_bp")
    service = bp_frac(values, "service_bp")
    if not 0 < absence < 1 or not 0 < service < 1:
        raise unusable("out_of_range", "absenteeism_bp and service_bp must be inside 1..9999")
    attend_probability = 1 - float(absence)

    def coverage(roster: int) -> float:
        return sum(
            math.comb(roster, present)
            * attend_probability**present
            * float(absence) ** (roster - present)
            for present in range(needed, roster + 1)
        )

    roster = needed
    while coverage(roster) < float(service):
        roster += 1
        if roster > needed * 3:
            raise unusable("out_of_range", "service level unreachable within triple roster")
    return {
        "operators_needed": needed,
        "roster_operators": roster,
        "buffer_operators": roster - needed,
        "coverage_probability": v.quantize(Decimal(str(coverage(roster))), "0.0001"),
        "expected_attending": v.quantize(Decimal(roster) * (1 - absence)),
        "verdict": "buffer_needed" if roster > needed else "roster_exact",
    }


@C("failures_per_month lead_months service_bp:bp=9500")
def poisson_spares(values: Values) -> dict[str, object]:
    """Spare-parts stock for Poisson machine failures over lead time.

    Demand during replenishment lead time is Poisson with mean rate
    times lead; stock is the smallest count whose cumulative
    probability reaches the service level, for needles, loopers and
    motors whose absence stops a line outright.
    """
    poisson_spares_rate = positive(values, "failures_per_month")
    lead = positive(values, "lead_months")
    service = bp_frac(values, "service_bp")
    if not 0 < service < 1:
        raise unusable("out_of_range", "service_bp must be inside 1..9999", field="service_bp")
    mean_demand = float(poisson_spares_rate * lead)
    cumulative = math.exp(-mean_demand)
    stock = 0
    term = cumulative
    while cumulative < float(service):
        stock += 1
        term *= mean_demand / stock
        cumulative += term
        if stock > 10000:
            raise unusable("out_of_range", "service level unreachable within 10000 spares")
    return {
        "mean_lead_demand": v.quantize(poisson_spares_rate * lead, "0.0001"),
        "stock_units": stock,
        "coverage_probability": v.quantize(Decimal(str(cumulative)), "0.0001"),
        "expected_shortage": v.quantize(
            Decimal(
                str(
                    sum(
                        (demand - stock)
                        * math.exp(-mean_demand)
                        * mean_demand**demand
                        / math.factorial(demand)
                        for demand in range(stock + 1, stock + 60)
                    )
                )
            ),
            "0.0001",
        ),
        "verdict": "stock_buffer" if stock > math.ceil(mean_demand) else "stock_mean",
    }


@C("bottleneck_per_day upstream_per_day variability_bp:bp=2000")
def bottleneck_buffer_days(values: Values) -> dict[str, object]:
    """Buffer stock ahead of the bottleneck, in days of its consumption.

    The bottleneck must never starve: buffer covers upstream output
    variability over a replenishment cycle, scaled by the stated
    coefficient of variation. If upstream cannot outrun the
    bottleneck on average, no buffer size fixes the line.
    """
    bottleneck = positive(values, "bottleneck_per_day")
    upstream = positive(values, "upstream_per_day")
    variability = bp_frac(values, "variability_bp")
    if upstream <= bottleneck:
        raise unusable(
            "upstream_starves_bottleneck",
            f"upstream {upstream}/day cannot feed bottleneck {bottleneck}/day",
        )
    surplus_ratio = (upstream - bottleneck) / bottleneck
    buffer_days = variability / surplus_ratio if surplus_ratio else Decimal(0)
    buffer_pieces = buffer_days * bottleneck
    return {
        "surplus_ratio": v.quantize(surplus_ratio, "0.0001"),
        "buffer_days": v.quantize(buffer_days),
        "buffer_pieces": ceil(buffer_pieces),
        "verdict": "buffer_large" if buffer_days > 5 else "buffer_lean",
    }


@C("line_cost_cents:i daily_margin_cents:i ramp_days:i=30 ramp_efficiency_bp:bp=6000")
def replication_payback(values: Values) -> dict[str, object]:
    """Payback for replicating a sewing line, including its ramp.

    A copied line earns ramp efficiency during its learning days and
    full margin after; payback counts both phases exactly instead of
    dividing cost by mature margin, which flatters every replication
    proposal by the length of the ramp.
    """
    cost = Decimal(positive_int(values, "line_cost_cents"))
    replication_payback_margin = Decimal(positive_int(values, "daily_margin_cents"))
    ramp_days = positive_int(values, "ramp_days")
    ramp_efficiency = bp_frac(values, "ramp_efficiency_bp")
    if not 0 < ramp_efficiency <= 1:
        raise unusable("out_of_range", "ramp_efficiency_bp must be inside 1..10000")
    ramp_earnings = replication_payback_margin * ramp_efficiency * ramp_days
    if ramp_earnings >= cost:
        payback = cost / (replication_payback_margin * ramp_efficiency)
    else:
        payback = Decimal(ramp_days) + (cost - ramp_earnings) / replication_payback_margin
    naive = cost / replication_payback_margin
    return {
        "ramp_earnings_cents": ceil(ramp_earnings),
        "payback_days": v.quantize(payback),
        "naive_payback_days": v.quantize(naive),
        "ramp_cost_days": v.quantize(payback - naive),
        "verdict": "fast_payback" if payback <= 180 else "slow_payback",
    }


CAPACITY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
