"""Schedule-risk arithmetic: crashing, buffers, milestones, cutoffs.

Crashing prices a day saved against the late penalty it avoids,
buffer consumption compares buffer burned with chain completion,
and cutoff risk compares packing days still needed with days left.
Every threshold is declared in the verdict, not buried in a score.
"""

from __future__ import annotations

from decimal import Decimal
from statistics import NormalDist

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    ceil,
    d,
    grouped,
    i,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("planning")


@C(
    "normal_duration_days:i crash_duration_days:i normal_cost_cents:i"
    " crash_cost_cents:i late_penalty_cents_per_day:i=0"
)
def schedule_crashing_cost(values: Values) -> dict[str, object]:
    """Cost slope of crashing a schedule against late penalty avoided."""
    normal_days = positive_int(values, "normal_duration_days")
    crash_days = positive_int(values, "crash_duration_days")
    normal_cost = i(values, "normal_cost_cents")
    crash_cost = i(values, "crash_cost_cents")
    penalty = i(values, "late_penalty_cents_per_day")
    if crash_days >= normal_days:
        raise unusable("bad_duration", "crash_duration_days must be below normal_duration_days")
    days_saved = normal_days - crash_days
    premium = crash_cost - normal_cost
    benefit = days_saved * penalty
    net = benefit - premium
    if premium <= 0:
        schedule_crashing_verdict = "crash_dominates"
    elif net > 0:
        schedule_crashing_verdict = "crash_pays"
    elif net < 0:
        schedule_crashing_verdict = "do_not_crash"
    else:
        schedule_crashing_verdict = "break_even"
    return {
        "days_saved": days_saved,
        "crashing_premium_cents": premium,
        "cost_slope_cents_per_day": v.quantize(Decimal(premium) / days_saved, "1"),
        "penalty_avoided_cents": benefit,
        "net_benefit_cents": net,
        "verdict": schedule_crashing_verdict,
    }


@C("total_buffer_days buffer_consumed_days chain_complete_bp:bp")
def buffer_consumption(values: Values) -> dict[str, object]:
    """Buffer burned against chain completion, with projected need.

    Consuming buffer faster than the chain completes is the fever
    chart signal: the ratio projects total buffer required if the
    current burn rate continues to completion.
    """
    buffer_consumption_total = positive(values, "total_buffer_days")
    consumed = d(values, "buffer_consumed_days")
    complete = bp_frac(values, "chain_complete_bp")
    if consumed > buffer_consumption_total:
        raise unusable("buffer_exhausted", "buffer_consumed_days exceeds total buffer")
    consumption_pct = pct(consumed, buffer_consumption_total)
    completion_pct = complete * 100
    ratio = (consumed / buffer_consumption_total) / complete if complete else Decimal(0)
    projected = consumed / complete if complete else consumed
    if complete == 0:
        buffer_consumption_verdict = "chain_not_started"
    elif ratio > Decimal("1.5"):
        buffer_consumption_verdict = "buffer_critical"
    elif ratio > 1:
        buffer_consumption_verdict = "buffer_watch"
    else:
        buffer_consumption_verdict = "buffer_healthy"
    return {
        "buffer_consumption_pct": consumption_pct,
        "chain_completion_pct": v.quantize(completion_pct),
        "consumption_ratio": v.quantize(ratio, "0.0001"),
        "remaining_buffer_days": v.quantize(buffer_consumption_total - consumed),
        "projected_buffer_needed_days": v.quantize(projected),
        "projected_overrun_days": v.quantize(max(projected - buffer_consumption_total, Decimal(0))),
        "verdict": buffer_consumption_verdict,
    }


@C("days_to_ship:i open_tasks:i overdue_tasks:i blocked_tasks:i packed_bp:bp")
def milestone_risk_score(values: Values) -> dict[str, object]:
    """Declared milestone risk score from overdue, blocked and packing.

    Deductions: ten per overdue task capped at forty, fifteen per
    blocked task capped at thirty, packing shortfall scaled to
    twenty, and ten for open tasks inside the final week. Components
    are stated so the score can be argued with.
    """
    days_to_ship = i(values, "days_to_ship")
    open_tasks = i(values, "open_tasks")
    overdue = i(values, "overdue_tasks")
    blocked = i(values, "blocked_tasks")
    packed = bp_frac(values, "packed_bp")
    if overdue > open_tasks or blocked > open_tasks:
        raise unusable("bad_task_counts", "overdue and blocked tasks cannot exceed open tasks")
    components = {
        "overdue_deduction": Decimal(min(overdue * 10, 40)),
        "blocked_deduction": Decimal(min(blocked * 15, 30)),
        "packing_deduction": v.quantize((1 - packed) * 20),
        "time_deduction": Decimal(10 if days_to_ship <= 7 and open_tasks else 0),
    }
    milestone_risk_score = max(Decimal(100) - sum(components.values(), Decimal(0)), Decimal(0))
    if milestone_risk_score >= 85:
        band = "ready"
    elif milestone_risk_score >= 70:
        band = "watch"
    elif milestone_risk_score >= 50:
        band = "at_risk"
    else:
        band = "critical"
    return {
        "components": {
            key: str(milestone_risk_value) for key, milestone_risk_value in components.items()
        },
        "score": str(v.quantize(milestone_risk_score)),
        "band": band,
        "verdict": band,
    }


@C(
    "old_quantity:i new_quantity:i unit_price_cents:i produced_pieces:i=0"
    " stranded_cost_cents_per_piece:i=0"
)
def amendment_impact_cost(values: Values) -> dict[str, object]:
    """Quantity amendment value delta and stranded production cost.

    Cutting quantity below pieces already produced strands those
    pieces at the stated cost; the value delta alone hides that.
    """
    old = positive_int(values, "old_quantity")
    new = positive_int(values, "new_quantity")
    price = i(values, "unit_price_cents")
    produced = i(values, "produced_pieces")
    stranded_rate = i(values, "stranded_cost_cents_per_piece")
    delta_pieces = new - old
    value_delta = delta_pieces * price
    stranded = max(produced - new, 0)
    stranded_cost = stranded * stranded_rate
    if stranded:
        amendment_impact_verdict = "quantity_cut_strands_production"
    elif delta_pieces > 0:
        amendment_impact_verdict = "quantity_increase"
    elif delta_pieces < 0:
        amendment_impact_verdict = "quantity_reduction_absorbed"
    else:
        amendment_impact_verdict = "no_change"
    return {
        "delta_pieces": delta_pieces,
        "value_delta_cents": value_delta,
        "stranded_pieces": stranded,
        "stranded_cost_cents": stranded_cost,
        "net_impact_cents": value_delta - stranded_cost,
        "verdict": amendment_impact_verdict,
    }


@C("days_to_cutoff:i remaining_pieces:i daily_packing_pieces:i")
def booking_cutoff_risk(values: Values) -> dict[str, object]:
    """Packing days still needed against days left to booking cutoff."""
    days_left = i(values, "days_to_cutoff")
    remaining = i(values, "remaining_pieces")
    daily = positive_int(values, "daily_packing_pieces")
    days_needed = ceil(Decimal(remaining) / daily) if remaining else 0
    slack = days_left - days_needed
    required_daily = ceil(Decimal(remaining) / days_left) if remaining and days_left else remaining
    if remaining == 0:
        booking_cutoff_verdict = "ready_to_load"
    elif slack < 0:
        booking_cutoff_verdict = "will_miss_cutoff"
    elif slack == 0:
        booking_cutoff_verdict = "exactly_tight"
    elif slack <= 2:
        booking_cutoff_verdict = "tight"
    else:
        booking_cutoff_verdict = "comfortable"
    return {
        "days_needed": days_needed,
        "slack_days": slack,
        "required_daily_packing_pieces": required_daily,
        "verdict": booking_cutoff_verdict,
    }


@C("mean_lead_days sigma_lead_days service_bp:bp=9500")
def lead_time_variability(values: Values) -> dict[str, object]:
    """Planned lead time with safety allowance for a service level.

    Safety days are the normal quantile at the stated service level
    times lead-time sigma; variability is judged by sigma over mean,
    so a long stable lead time is not confused with a risky one.
    """
    mean = positive(values, "mean_lead_days")
    sigma = d(values, "sigma_lead_days")
    service = bp_frac(values, "service_bp")
    if service <= Decimal("0.5") or service >= 1:
        raise unusable("bad_service_level", "service_bp must be between 5000 and 10000")
    z = Decimal(str(NormalDist().inv_cdf(float(service))))
    safety = z * sigma
    variability = sigma / mean
    if variability > Decimal("0.3"):
        lead_time_verdict = "high_variability"
    elif variability > Decimal("0.15"):
        lead_time_verdict = "moderate_variability"
    else:
        lead_time_verdict = "stable_lead_time"
    return {
        "service_level_pct": v.quantize(service * 100),
        "z_value": v.quantize(z, "0.0001"),
        "safety_lead_days": v.quantize(safety),
        "planned_lead_days": v.quantize(mean + safety),
        "variability_ratio": v.quantize(variability, "0.0001"),
        "verdict": lead_time_verdict,
    }


SCHEDULE_RISK_CALCS: tuple[Calc, ...] = C.calcs
