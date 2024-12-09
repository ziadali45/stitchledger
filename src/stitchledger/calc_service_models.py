"""Service-level arithmetic: newsvendor, Erlang-C, shade and sizes.

Split from the optimisation calculators; each model prices a service
level or allocation decision from its stated inputs.
"""

from __future__ import annotations

import math
from decimal import Decimal
from statistics import NormalDist

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, decimal_list, grouped, pct, positive, positive_int
from stitchledger.errors import unusable

C = grouped("planning")


@C("demand_mean demand_std margin_cents:i markdown_loss_cents:i")
def newsvendor_quantity(values: Values) -> dict[str, object]:
    """Order quantity for a one-shot style under uncertain demand.

    The critical fractile balances margin on a sold garment against
    markdown loss on an unsold one; the normal quantile at that
    fractile sets the buffer over mean demand. Over-ordering a
    fashion style is priced here before fabric is committed.
    """
    mean = positive(values, "demand_mean")
    std = positive(values, "demand_std")
    newsvendor_quantity_margin = Decimal(positive_int(values, "margin_cents"))
    loss = Decimal(positive_int(values, "markdown_loss_cents"))
    fractile = newsvendor_quantity_margin / (newsvendor_quantity_margin + loss)
    z_score = Decimal(str(NormalDist().inv_cdf(float(fractile))))
    newsvendor_quantity_value = mean + z_score * std
    if newsvendor_quantity_value < 0:
        raise unusable("out_of_range", "critical fractile implies a negative order quantity")
    return {
        "critical_fractile": v.quantize(fractile, "0.0001"),
        "service_level_pct": pct(newsvendor_quantity_margin, newsvendor_quantity_margin + loss),
        "z_score": v.quantize(z_score, "0.0001"),
        "buffer_pieces": v.quantize(z_score * std),
        "order_quantity": v.quantize(newsvendor_quantity_value),
        "verdict": "order_above_mean" if z_score > 0 else "order_below_mean",
    }


@C("arrivals_per_hour service_minutes inspectors:i")
def erlang_c_wait(values: Values) -> dict[str, object]:
    """Erlang-C waiting risk for final-inspection stations.

    Lots arrive for inspection and queue when every inspector is busy;
    the Erlang-C probability that an arrival waits, and its expected
    wait, decide whether one more inspector pays during peak weeks.
    Utilisation at or above one refuses: the queue never clears.
    """
    arrivals = positive(values, "arrivals_per_hour")
    service = positive(values, "service_minutes")
    inspectors = positive_int(values, "inspectors")
    offered = arrivals * service / Decimal(60)
    utilisation = offered / inspectors
    if utilisation >= 1:
        raise unusable(
            "queue_unstable", f"{inspectors} inspector(s) cannot clear {arrivals} arrivals/hour"
        )
    erlang_c_load = float(offered)
    terms = sum(erlang_c_load**k / math.factorial(k) for k in range(inspectors))
    tail = erlang_c_load**inspectors / math.factorial(inspectors) / (1 - float(utilisation))
    wait_probability = Decimal(str(tail / (terms + tail)))
    expected_wait = wait_probability * service / (inspectors - offered)
    return {
        "offered_load_erlangs": v.quantize(offered, "0.0001"),
        "utilisation_pct": pct(offered, Decimal(inspectors)),
        "wait_probability": v.quantize(wait_probability, "0.0001"),
        "expected_wait_minutes": v.quantize(expected_wait),
        "verdict": "add_inspector" if wait_probability > Decimal("0.5") else "staffing_ok",
    }


@C("shade_delta_e:t")
def shade_sequence(values: Values) -> dict[str, object]:
    """Shade-lot sewing order minimising visible shade jumps.

    Lots are chained nearest-neighbour by delta-E from the first lot,
    so consecutive bundles differ as little as the available lots
    allow. The total jump of the stated order is reported beside the
    chained order, making the saving from resequencing explicit.
    """
    deltas = decimal_list(values, "shade_delta_e")
    if len(deltas) < 2:
        raise unusable("out_of_range", "shade_delta_e needs at least two lots")
    stated_jump = sum(
        (abs(deltas[lot + 1] - deltas[lot]) for lot in range(len(deltas) - 1)), Decimal(0)
    )
    remaining = set(range(1, len(deltas)))
    chained = [0]
    chained_jump = Decimal(0)
    while remaining:
        current = deltas[chained[-1]]
        nearest = min(remaining, key=lambda lot: (abs(deltas[lot] - current), lot))
        chained_jump += abs(deltas[nearest] - current)
        chained.append(nearest)
        remaining.remove(nearest)
    return {
        "lots": len(deltas),
        "stated_order_jump": v.quantize(stated_jump),
        "chained_order": ",".join(str(lot + 1) for lot in chained),
        "chained_jump": v.quantize(chained_jump),
        "jump_saved": v.quantize(stated_jump - chained_jump),
        "verdict": "resequence" if chained_jump < stated_jump else "order_ok",
    }


@C("size_ratios:t total_pieces:i")
def size_curve_allocation(values: Values) -> dict[str, object]:
    """Largest-remainder split of an order quantity across sizes.

    Exact shares rarely land on whole garments; flooring every size
    then dealing the leftover pieces to the largest fractional parts
    keeps the total exact and each size within one piece of its
    ratio share, which is what the cutting lay is built from.
    """
    ratios = decimal_list(values, "size_ratios")
    total_pieces = positive_int(values, "total_pieces")
    ratio_sum = sum(ratios, Decimal(0))
    if ratio_sum <= 0 or any(ratio < 0 for ratio in ratios):
        raise unusable("out_of_range", "size_ratios must be non-negative with a positive sum")
    exact = [ratio * total_pieces / ratio_sum for ratio in ratios]
    allocated = [int(size_curve_share) for size_curve_share in exact]
    leftover = total_pieces - sum(allocated)
    by_remainder = sorted(
        range(len(ratios)), key=lambda slot: exact[slot] - allocated[slot], reverse=True
    )
    for slot in by_remainder[:leftover]:
        allocated[slot] += 1
    drift = max(
        (abs(Decimal(allocated[slot]) - exact[slot]) for slot in range(len(ratios))),
        default=Decimal(0),
    )
    return {
        "sizes": len(ratios),
        "allocated_pieces": ",".join(str(size_curve_pieces) for size_curve_pieces in allocated),
        "total_pieces": sum(allocated),
        "max_drift_pieces": v.quantize(drift, "0.0001"),
        "verdict": "exact_total" if sum(allocated) == total_pieces else "drift",
    }


SERVICE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
