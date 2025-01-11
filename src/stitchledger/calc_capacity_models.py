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
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("planning")


@C("arrivals_per_hour service_minutes")
def mm1_queue(values: Values) -> dict[str, object]:
    """Single-server queue at a bottleneck operation or inspection point.

    Mean waiting time grows with utilisation over one-minus-utilisation,
    so a station planned at ninety percent already queues nine service
    times on average. Utilisation at or above one refuses outright.
    """
    arrivals = values.positive("arrivals_per_hour")
    service = values.positive("service_minutes")
    utilisation = arrivals * service / Decimal(60)
    if utilisation >= 1:
        raise unusable(
            "queue_unstable",
            f"arrivals {arrivals}/hour exceed one server at {service} minutes each",
        )
    mean_wait = utilisation / (1 - utilisation) * service
    mean_system = service / (1 - utilisation)
    mean_queue = arrivals * mean_wait / Decimal(60)
    return verdict_payload(
        "queue_risk" if utilisation > Decimal("0.85") else "queue_ok",
        utilisation_pct=pct(utilisation, Decimal(1)),
        mean_wait_minutes=v.quantize(mean_wait),
        mean_time_in_system_minutes=v.quantize(mean_system),
        mean_queue_length=v.quantize(mean_queue, "0.0001"),
    )


@C("wip_pieces throughput_per_day stated_lead_days")
def littles_law_check(values: Values) -> dict[str, object]:
    """Little's-law audit of a stated lead time against WIP and output.

    Work in progress divided by daily throughput is the lead time the
    floor is actually delivering; a stated lead time far below it
    means the plan promises flow the current WIP cannot support.
    """
    wip = values.positive("wip_pieces")
    throughput = values.positive("throughput_per_day")
    stated = values.positive("stated_lead_days")
    implied = wip / throughput
    littles_law_gap = implied - stated
    return verdict_payload(
        "lead_time_understated" if littles_law_gap > stated / 10 else "lead_time_honest",
        implied_lead_days=v.quantize(implied),
        stated_lead_days=v.quantize(stated),
        gap_days=v.quantize(littles_law_gap),
        wip_for_stated_lead=v.quantize(throughput * stated),
        wip_excess_pieces=v.quantize(wip - throughput * stated),
    )


@C("operators:i shift_minutes:i shifts:i days_per_week:i efficiency_bp:bp smv_minutes")
def shift_pattern_capacity(values: Values) -> dict[str, object]:
    """Weekly pieces from a shift pattern at stated efficiency and SMV.

    Available minutes are operators times shift length times shifts
    and days, discounted by efficiency; dividing by garment SMV gives
    the honest weekly output a second shift or a sixth day buys.
    """
    shift_pattern_operators = values.positive_int("operators")
    shift_minutes = values.positive_int("shift_minutes")
    shifts = values.positive_int("shifts")
    shift_pattern_days = values.positive_int("days_per_week")
    if shifts > 3 or shift_pattern_days > 7:
        raise unusable("out_of_range", "shifts must be 1-3 and days_per_week 1-7")
    efficiency = values.bp_frac("efficiency_bp")
    if efficiency <= 0 or efficiency > 1:
        raise unusable("out_of_range", "efficiency_bp must be between 1 and 10000")
    smv = values.positive("smv_minutes")
    attended = Decimal(shift_pattern_operators * shift_minutes * shifts * shift_pattern_days)
    earned = attended * efficiency
    shift_pattern_pieces = earned / smv
    return verdict_payload(
        "two_shift" if shifts >= 2 else "single_shift",
        attended_minutes_week=int(attended),
        earned_minutes_week=v.quantize(earned),
        pieces_per_week=v.quantize(shift_pattern_pieces),
        pieces_per_day=v.quantize(shift_pattern_pieces / shift_pattern_days),
        pieces_per_operator_day=v.quantize(
            shift_pattern_pieces / shift_pattern_days / shift_pattern_operators
        ),
    )


@C("first_unit_minutes learning_bp:bp units:i")
def learning_adjusted_output(values: Values) -> dict[str, object]:
    """Cumulative time for a run under a stated learning rate.

    Unit time falls by the learning rate at every doubling of
    cumulative output; integrating the power curve prices a new
    style's first order honestly instead of at mature SMV, which is
    where first-order margins usually leak.
    """
    first = values.positive("first_unit_minutes")
    learning = values.bp_frac("learning_bp")
    if not 0 < learning <= 1:
        raise unusable("out_of_range", "learning_bp must be between 1 and 10000")
    units = values.positive_int("units")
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
    return verdict_payload(
        "learning_costly"
        if learning_adjusted_total > mature_total * Decimal("1.1")
        else "near_mature",
        units=units,
        learning_exponent=v.quantize(Decimal(str(exponent)), "0.0001"),
        last_unit_minutes=v.quantize(last_unit, "0.0001"),
        cumulative_minutes=v.quantize(learning_adjusted_total),
        average_minutes=v.quantize(learning_adjusted_total / units, "0.0001"),
        learning_premium_minutes=v.quantize(learning_adjusted_total - mature_total),
    )


@C("operators_needed:i absenteeism_bp:bp service_bp:bp=9500")
def absenteeism_staffing_buffer(values: Values) -> dict[str, object]:
    """Operators to roster so attendance covers the line on most days.

    Attendance is binomial; the roster size is the smallest whose
    probability of at least the needed operators attending reaches
    the stated service level. Planning to the mean absence rate
    leaves the line short roughly half of all days.
    """
    needed = values.positive_int("operators_needed")
    absence = values.bp_frac("absenteeism_bp")
    service = values.bp_frac("service_bp")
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
    return verdict_payload(
        "buffer_needed" if roster > needed else "roster_exact",
        operators_needed=needed,
        roster_operators=roster,
        buffer_operators=roster - needed,
        coverage_probability=v.quantize(Decimal(str(coverage(roster))), "0.0001"),
        expected_attending=v.quantize(Decimal(roster) * (1 - absence)),
    )


@C("failures_per_month lead_months service_bp:bp=9500")
def poisson_spares(values: Values) -> dict[str, object]:
    """Spare-parts stock for Poisson machine failures over lead time.

    Demand during replenishment lead time is Poisson with mean rate
    times lead; stock is the smallest count whose cumulative
    probability reaches the service level, for needles, loopers and
    motors whose absence stops a line outright.
    """
    poisson_spares_rate = values.positive("failures_per_month")
    lead = values.positive("lead_months")
    service = values.bp_frac("service_bp")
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
    return verdict_payload(
        "stock_buffer" if stock > math.ceil(mean_demand) else "stock_mean",
        mean_lead_demand=v.quantize(poisson_spares_rate * lead, "0.0001"),
        stock_units=stock,
        coverage_probability=v.quantize(Decimal(str(cumulative)), "0.0001"),
        expected_shortage=v.quantize(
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
    )


@C("bottleneck_per_day upstream_per_day variability_bp:bp=2000")
def bottleneck_buffer_days(values: Values) -> dict[str, object]:
    """Buffer stock ahead of the bottleneck, in days of its consumption.

    The bottleneck must never starve: buffer covers upstream output
    variability over a replenishment cycle, scaled by the stated
    coefficient of variation. If upstream cannot outrun the
    bottleneck on average, no buffer size fixes the line.
    """
    bottleneck = values.positive("bottleneck_per_day")
    upstream = values.positive("upstream_per_day")
    variability = values.bp_frac("variability_bp")
    if upstream <= bottleneck:
        raise unusable(
            "upstream_starves_bottleneck",
            f"upstream {upstream}/day cannot feed bottleneck {bottleneck}/day",
        )
    surplus_ratio = (upstream - bottleneck) / bottleneck
    buffer_days = variability / surplus_ratio if surplus_ratio else Decimal(0)
    buffer_pieces = buffer_days * bottleneck
    return verdict_payload(
        "buffer_large" if buffer_days > 5 else "buffer_lean",
        surplus_ratio=v.quantize(surplus_ratio, "0.0001"),
        buffer_days=v.quantize(buffer_days),
        buffer_pieces=ceil(buffer_pieces),
    )


@C("line_cost_cents:i daily_margin_cents:i ramp_days:i=30 ramp_efficiency_bp:bp=6000")
def replication_payback(values: Values) -> dict[str, object]:
    """Payback for replicating a sewing line, including its ramp.

    A copied line earns ramp efficiency during its learning days and
    full margin after; payback counts both phases exactly instead of
    dividing cost by mature margin, which flatters every replication
    proposal by the length of the ramp.
    """
    cost = Decimal(values.positive_int("line_cost_cents"))
    replication_payback_margin = Decimal(values.positive_int("daily_margin_cents"))
    ramp_days = values.positive_int("ramp_days")
    ramp_efficiency = values.bp_frac("ramp_efficiency_bp")
    if not 0 < ramp_efficiency <= 1:
        raise unusable("out_of_range", "ramp_efficiency_bp must be inside 1..10000")
    ramp_earnings = replication_payback_margin * ramp_efficiency * ramp_days
    if ramp_earnings >= cost:
        payback = cost / (replication_payback_margin * ramp_efficiency)
    else:
        payback = Decimal(ramp_days) + (cost - ramp_earnings) / replication_payback_margin
    naive = cost / replication_payback_margin
    return verdict_payload(
        "fast_payback" if payback <= 180 else "slow_payback",
        ramp_earnings_cents=ceil(ramp_earnings),
        payback_days=v.quantize(payback),
        naive_payback_days=v.quantize(naive),
        ramp_cost_days=v.quantize(payback - naive),
    )


CAPACITY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
