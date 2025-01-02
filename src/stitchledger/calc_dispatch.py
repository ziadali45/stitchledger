"""Dispatch arithmetic: critical ratios, pull limits and levelling.

These calculators price the same pooled-capacity question the dispatch
domain answers from live orders, for one stated set of numbers: is the
work feasible in the window, how much work-in-progress a pull system
may hold, and how a levelled day splits across styles.
"""

from __future__ import annotations

from decimal import Decimal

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


@C("days_left remaining_minutes daily_capacity_minutes")
def critical_ratio(values: Values) -> dict[str, object]:
    """Business days left per working day of remaining work."""
    critical_ratio_capacity = positive(values, "daily_capacity_minutes")
    remaining = positive(values, "remaining_minutes")
    work_days = remaining / critical_ratio_capacity
    ratio = d(values, "days_left") / work_days
    critical_ratio_state = (
        "expedite" if ratio < 1 else "tight" if ratio < Decimal("1.5") else "feasible"
    )
    return {
        "work_days": v.quantize(work_days, "0.001"),
        "critical_ratio": v.quantize(ratio, "0.001"),
        "state": critical_ratio_state,
    }


@C("daily_demand:i lead_days safety_bp:bp=1000 container_qty:i")
def kanban_cards(values: Values) -> dict[str, object]:
    """Pull cards to cover lead-time demand plus safety, by container."""
    demand = positive_int(values, "daily_demand")
    lead = positive(values, "lead_days")
    container = positive_int(values, "container_qty")
    covered = Decimal(demand) * lead * (1 + bp_frac(values, "safety_bp"))
    cards = ceil(covered / container)
    return {
        "demand_to_cover": v.quantize(covered, "0.01"),
        "cards": cards,
        "max_inventory": cards * container,
    }


@C("throughput_per_day flow_days buffer_bp:bp=1000")
def conwip_limit(values: Values) -> dict[str, object]:
    """Constant-WIP cap from Little's law at a stated flow time."""
    throughput = positive(values, "throughput_per_day")
    flow = positive(values, "flow_days")
    exact = throughput * flow * (1 + bp_frac(values, "buffer_bp"))
    return {
        "exact_wip": v.quantize(exact, "0.01"),
        "wip_cap_pieces": ceil(exact),
        "flow_days": v.quantize(flow, "0.01"),
    }


@C("style_a_share_bp:bp style_b_share_bp:bp daily_pieces:i shift_minutes=480")
def heijunka_mix(values: Values) -> dict[str, object]:
    """Levelled daily pieces per style, allocated by largest remainder."""
    share_a = i(values, "style_a_share_bp")
    share_b = i(values, "style_b_share_bp")
    if share_a + share_b > 10000:
        raise unusable("share_over_100", "style shares exceed 10000 basis points in total")
    heijunka_mix_pieces = positive_int(values, "daily_pieces")
    shift = positive(values, "shift_minutes")
    exact = [
        Decimal(heijunka_mix_pieces * heijunka_mix_share) / 10000
        for heijunka_mix_share in (share_a, share_b, 10000 - share_a - share_b)
    ]
    allocated = [int(part) for part in exact]
    for index in sorted(range(3), key=lambda k: exact[k] - allocated[k], reverse=True):
        if sum(allocated) >= heijunka_mix_pieces:
            break
        allocated[index] += 1
    a_pieces, b_pieces, other_pieces = allocated
    return {
        "style_a_pieces": a_pieces,
        "style_b_pieces": b_pieces,
        "other_pieces": other_pieces,
        "style_a_interval_minutes": v.quantize(shift / a_pieces, "0.01") if a_pieces else None,
        "style_b_interval_minutes": v.quantize(shift / b_pieces, "0.01") if b_pieces else None,
    }


@C("styles:i changeover_minutes available_minutes runs_per_style:i=1")
def changeover_sequence(values: Values) -> dict[str, object]:
    """Shift minutes lost to style changeovers at a stated run count."""
    styles = positive_int(values, "styles")
    runs = positive_int(values, "runs_per_style")
    changeover = positive(values, "changeover_minutes")
    available = positive(values, "available_minutes")
    switches = styles * runs - 1
    lost = Decimal(switches) * changeover
    sewing = available - lost
    return {
        "switches": switches,
        "changeover_minutes_total": v.quantize(lost, "0.01"),
        "sewing_minutes_left": v.quantize(sewing, "0.01"),
        "changeover_share_pct": pct(lost, available),
        "verdict": "feasible" if sewing > 0 else "infeasible",
    }


@C("job_a_minutes job_a_due_days job_b_minutes job_b_due_days daily_capacity_minutes")
def dispatch_tardiness(values: Values) -> dict[str, object]:
    """Total tardiness of two jobs in each order on pooled capacity."""
    dispatch_tardiness_capacity = positive(values, "daily_capacity_minutes")
    minutes_a = positive(values, "job_a_minutes")
    minutes_b = positive(values, "job_b_minutes")
    due_a = d(values, "job_a_due_days")
    due_b = d(values, "job_b_due_days")

    def tardiness(
        first_minutes: Decimal, first_due: Decimal, second_minutes: Decimal, second_due: Decimal
    ) -> Decimal:
        first_finish = first_minutes / dispatch_tardiness_capacity
        second_finish = (first_minutes + second_minutes) / dispatch_tardiness_capacity
        return max(first_finish - first_due, Decimal(0)) + max(
            second_finish - second_due, Decimal(0)
        )

    a_first = tardiness(minutes_a, due_a, minutes_b, due_b)
    b_first = tardiness(minutes_b, due_b, minutes_a, due_a)
    better = "a_first" if a_first < b_first else "b_first" if b_first < a_first else "either"
    return {
        "a_first_tardiness_days": v.quantize(a_first, "0.001"),
        "b_first_tardiness_days": v.quantize(b_first, "0.001"),
        "better_sequence": better,
    }


DISPATCH_CALCS: tuple[Calc, ...] = C.calcs
