"""Order depth: ship windows, buyer cadence and matrix shape.

An order book total hides where it breaks: the one ship week that
overloads the floor, the buyer whose cadence has lapsed, the colour
tail that cannot fill a lay. Each model states its list inputs and
answers in exact Decimal pieces, days or percents, with the verdict
threshold declared in the body.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, ceil, paired_lengths, pct
from stitchledger.engine import finance as C
from stitchledger.errors import out_of_range


def _order_median(entries: list[int]) -> Decimal:
    """Exact median of a count list, halves kept as Decimal."""
    ordered = sorted(entries)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return Decimal(ordered[middle])
    return (Decimal(ordered[middle - 1]) + ordered[middle]) / 2


@C("quantities:t ship_weeks:t capacity_per_week:i")
def order_ship_window_load(values: Values) -> CalcResult:
    """Order quantities grouped into ship weeks against weekly capacity.

    Orders are summed into their ship week before judging, so three
    modest orders landing together overload the week even though no
    single order looks large; empty weeks inside the span are named
    because they are the room a slipped order could move into.
    """
    quantities = values.int_list("quantities")
    ship_weeks = values.int_list("ship_weeks")
    orders = paired_lengths(quantities, ship_weeks, "quantities/ship_weeks")
    capacity = values.positive_int("capacity_per_week")
    if any(quantity <= 0 for quantity in quantities):
        raise out_of_range("quantities entries must be positive", field="quantities")
    if any(week <= 0 for week in ship_weeks):
        raise out_of_range("ship_weeks entries must be positive", field="ship_weeks")
    weekly: dict[int, int] = {}
    for quantity, week in zip(quantities, ship_weeks, strict=True):
        weekly[week] = weekly.get(week, 0) + quantity
    span = max(ship_weeks) - min(ship_weeks) + 1
    peak_week = max(weekly, key=lambda week: weekly[week])
    overloaded = sum(1 for load in weekly.values() if load > capacity)
    utilisation = pct(Decimal(sum(quantities)), Decimal(capacity * span))
    if overloaded:
        verdict = "window_overloaded"
    elif utilisation >= 85:
        verdict = "window_tight"
    else:
        verdict = "window_spread"
    return verdict, { "orders": orders,
        "total_quantity": sum(quantities),
        "weeks_span": span,
        "peak_week": peak_week,
        "peak_week_quantity": weekly[peak_week],
        "overloaded_weeks": overloaded,
        "empty_weeks": span - len(weekly),
        "capacity_utilisation_pct": utilisation,
    }


@C("order_gap_days:t stale_gap_days:i=60")
def buyer_order_cadence(values: Values) -> CalcResult:
    """Gaps between one buyer's orders against a staleness ceiling.

    A healthy mean gap can hide one long silence after which the
    buyer may have moved the programme elsewhere; gaps past the
    ceiling are counted, not averaged away, and the median states
    the normal rhythm the silence broke.
    """
    gaps = values.int_list("order_gap_days")
    stale = values.positive_int("stale_gap_days")
    mean_gap = Decimal(sum(gaps)) / len(gaps)
    lapsed = sum(1 for gap in gaps if gap > stale)
    if lapsed:
        verdict = "cadence_lapsed"
    elif mean_gap > 45:
        verdict = "cadence_slow"
    else:
        verdict = "cadence_regular"
    return verdict, { "gaps": len(gaps),
        "orders_implied": len(gaps) + 1,
        "mean_gap_days": v.quantize(mean_gap),
        "median_gap_days": v.quantize(_order_median(gaps)),
        "longest_gap_days": max(gaps),
        "gaps_over_stale": lapsed,
        "stale_gap_share_pct": pct(Decimal(lapsed), Decimal(len(gaps))),
    }


@C("cell_quantities:t order_quantity:i")
def matrix_cell_balance(values: Values) -> CalcResult:
    """Colour/size matrix cells summed against the order quantity.

    The matrix is what cutting actually cuts, so a short matrix
    ships short however correct the header quantity looks; the
    largest cell share also names whether one size carries the
    order while the tail sizes wait for fabric.
    """
    cells = values.int_list("cell_quantities")
    order_quantity = values.positive_int("order_quantity")
    if any(cell <= 0 for cell in cells):
        raise out_of_range("cell_quantities entries must be positive", field="cell_quantities")
    matrix_quantity = sum(cells)
    difference = matrix_quantity - order_quantity
    if difference == 0:
        verdict = "matrix_balanced"
    elif difference < 0:
        verdict = "matrix_short"
    else:
        verdict = "matrix_over"
    return verdict, { "cells": len(cells),
        "matrix_quantity": matrix_quantity,
        "order_quantity": order_quantity,
        "difference": difference,
        "fill_pct": pct(Decimal(matrix_quantity), Decimal(order_quantity)),
        "largest_cell_share_pct": pct(Decimal(max(cells)), Decimal(matrix_quantity)),
        "smallest_cell": min(cells),
        "mean_cell_quantity": v.quantize(Decimal(matrix_quantity) / len(cells)),
    }


@C("colour_quantities:t min_colour_quantity:i")
def colourway_split_risk(values: Values) -> CalcResult:
    """Colourway quantities against the smallest viable colour run.

    A colour below the minimum still needs its own lay, shade lot
    and trim set; the tail quantity share prices that overhead
    against the whole order instead of counting colours alone.
    """
    colours = values.int_list("colour_quantities")
    minimum = values.positive_int("min_colour_quantity")
    if any(quantity <= 0 for quantity in colours):
        raise out_of_range("colour_quantities entries must be positive", field="colour_quantities")
    total = sum(colours)
    below = [quantity for quantity in colours if quantity < minimum]
    below_share = pct(Decimal(sum(below)), Decimal(total))
    if below_share >= 10:
        verdict = "colourway_tail_heavy"
    elif below:
        verdict = "colourway_tail_present"
    else:
        verdict = "colourway_viable"
    return verdict, { "colourways": len(colours),
        "total_quantity": total,
        "colours_below_minimum": len(below),
        "below_minimum_quantity": sum(below),
        "below_minimum_share_pct": below_share,
        "smallest_colour_share_pct": pct(Decimal(min(colours)), Decimal(total)),
        "largest_colour_share_pct": pct(Decimal(max(colours)), Decimal(total)),
    }


@C("size_quantities:t tail_share_bp:bp=500")
def size_tail_exposure(values: Values) -> CalcResult:
    """Size quantities against the share below which a size is tail.

    Extreme sizes at or below the tail share still take a marker
    position and a bundle ticket each; their combined share states
    how much of the order rides on sizes the ratio barely feeds.
    """
    sizes = values.int_list("size_quantities")
    tail_bp = values.integer("tail_share_bp")
    if any(quantity <= 0 for quantity in sizes):
        raise out_of_range("size_quantities entries must be positive", field="size_quantities")
    total = sum(sizes)
    threshold = Decimal(total * tail_bp) / 10_000
    tail = [quantity for quantity in sizes if Decimal(quantity) <= threshold]
    tail_share = pct(Decimal(sum(tail)), Decimal(total))
    if tail_share >= 10:
        verdict = "size_tail_heavy"
    elif tail:
        verdict = "size_tail_present"
    else:
        verdict = "size_tail_light"
    return verdict, { "sizes": len(sizes),
        "total_quantity": total,
        "tail_threshold_quantity": v.quantize(threshold),
        "tail_sizes": len(tail),
        "tail_quantity": sum(tail),
        "tail_share_pct": tail_share,
        "core_sizes": len(sizes) - len(tail),
        "largest_size_share_pct": pct(Decimal(max(sizes)), Decimal(total)),
    }


@C("amendment_deltas:t order_quantity:i")
def amendment_churn_profile(values: Values) -> CalcResult:
    """Absolute amendment quantity deltas against the order quantity.

    One large amendment and five small ones churn the plan
    differently: total churn prices the re-planning, the largest
    single delta names the amendment that moved fabric bookings,
    and the count past a tenth of the order separates noise from
    rework.
    """
    deltas = values.int_list("amendment_deltas")
    order_quantity = values.positive_int("order_quantity")
    churn = sum(deltas)
    churn_share = pct(Decimal(churn), Decimal(order_quantity))
    material = sum(1 for delta in deltas if delta * 10 > order_quantity)
    if churn_share >= 25:
        verdict = "amendment_churn_heavy"
    elif churn_share >= 10:
        verdict = "amendment_churn_material"
    else:
        verdict = "amendment_churn_light"
    return verdict, { "amendments": len(deltas),
        "total_delta_quantity": churn,
        "churn_share_pct": churn_share,
        "largest_delta": max(deltas),
        "mean_delta": v.quantize(Decimal(churn) / len(deltas)),
        "material_amendments": material,
        "quantity_after_churn": order_quantity - churn,
    }


@C("buyer_values_cents:t")
def buyer_concentration_ladder(values: Values) -> CalcResult:
    """Buyer order values ranked into top shares and an 80% ladder.

    The top buyer share states single-buyer risk, the top-three
    share states programme risk, and how few buyers reach four
    fifths of the book states how much of the factory a short
    list of cancellations could idle.
    """
    buyer_values = values.int_list("buyer_values_cents")
    if any(value <= 0 for value in buyer_values):
        raise out_of_range("buyer_values_cents entries must be positive",
                            field="buyer_values_cents")
    ranked = sorted(buyer_values, reverse=True)
    total = sum(ranked)
    cumulative = 0
    buyers_to_eighty = len(ranked)
    for position, value in enumerate(ranked, start=1):
        cumulative += value
        if cumulative * 5 >= total * 4:
            buyers_to_eighty = position
            break
    top_one = pct(Decimal(ranked[0]), Decimal(total))
    top_three = pct(Decimal(sum(ranked[:3])), Decimal(total))
    if top_one >= 40:
        verdict = "buyer_concentration_high"
    elif top_three >= 70:
        verdict = "buyer_concentration_grouped"
    else:
        verdict = "buyer_concentration_spread"
    return verdict, { "buyers": len(ranked),
        "total_value_cents": total,
        "top_buyer_share_pct": top_one,
        "top_three_share_pct": top_three,
        "buyers_to_eighty_pct": buyers_to_eighty,
        "smallest_buyer_share_pct": pct(Decimal(ranked[-1]), Decimal(total)),
        "mean_buyer_value_cents": v.quantize(Decimal(total) / len(ranked), "1"),
    }


@C("order_values_cents:t threshold_cents:i")
def order_value_ladder(values: Values) -> CalcResult:
    """Order values against a threshold the book is judged by.

    The mean flatters a book carried by one large order; the median
    beside it, the value share above the threshold and the largest
    order share separate a broad book from a single bet.
    """
    order_values = values.int_list("order_values_cents")
    threshold = values.positive_int("threshold_cents")
    if any(value <= 0 for value in order_values):
        raise out_of_range("order_values_cents entries must be positive",
                            field="order_values_cents")
    total = sum(order_values)
    above = [value for value in order_values if value > threshold]
    largest_share = pct(Decimal(max(order_values)), Decimal(total))
    if largest_share >= 40:
        verdict = "order_value_top_heavy"
    elif len(above) * 2 >= len(order_values):
        verdict = "order_value_broad"
    else:
        verdict = "order_value_small"
    return verdict, { "orders": len(order_values),
        "total_value_cents": total,
        "mean_order_value_cents": v.quantize(Decimal(total) / len(order_values), "1"),
        "median_order_value_cents": v.quantize(_order_median(order_values), "1"),
        "orders_above_threshold": len(above),
        "above_threshold_value_share_pct": pct(Decimal(sum(above)), Decimal(total)),
        "largest_order_share_pct": largest_share,
    }


@C("orders_per_week:t weekly_order_capacity:i")
def ship_date_bunching(values: Values) -> CalcResult:
    """Orders landing per ship week against weekly order capacity.

    Capacity here counts orders, not pieces: documentation, final
    audit and booking work scale with order count, so a week of
    many small orders bunches the office even at modest quantity.
    """
    weekly_orders = values.int_list("orders_per_week")
    capacity = values.positive_int("weekly_order_capacity")
    total = sum(weekly_orders)
    peak = max(weekly_orders)
    over = sum(1 for count in weekly_orders if count > capacity)
    utilisation = pct(Decimal(total), Decimal(capacity * len(weekly_orders)))
    if over:
        verdict = "ship_bunching_overloaded"
    elif utilisation >= 85:
        verdict = "ship_bunching_tight"
    else:
        verdict = "ship_bunching_spread"
    return verdict, { "weeks": len(weekly_orders),
        "total_orders": total,
        "mean_orders_per_week": v.quantize(Decimal(total) / len(weekly_orders)),
        "peak_week_orders": peak,
        "peak_week": weekly_orders.index(peak) + 1,
        "weeks_over_capacity": over,
        "empty_weeks": sum(1 for count in weekly_orders if count == 0),
        "order_capacity_utilisation_pct": utilisation,
    }


@C("order_values_cents:t weeks_late:t penalty_bp_per_week:bp cap_bp:bp=0")
def penalty_exposure_ladder(values: Values) -> CalcResult:
    """Late-penalty exposure per order with the contract cap applied.

    The cap binds order by order, so exposure summed from a mean
    lateness overstates what buyers can actually deduct; capped
    orders are counted because past the cap further delay is free
    to the factory and expensive only in goodwill.
    """
    order_values = values.int_list("order_values_cents")
    weeks_late = values.int_list("weeks_late")
    orders = paired_lengths(order_values, weeks_late, "order_values_cents/weeks_late")
    rate_bp = values.integer("penalty_bp_per_week")
    cap_bp = values.integer("cap_bp")
    penalties: list[int] = []
    capped = 0
    for value, weeks in zip(order_values, weeks_late, strict=True):
        accrued_bp = weeks * rate_bp
        if cap_bp and accrued_bp > cap_bp:
            capped += 1
            accrued_bp = cap_bp
        penalties.append(ceil(Decimal(value * accrued_bp) / 10_000))
    total_value = sum(order_values)
    total_penalty = sum(penalties)
    penalty_share = pct(Decimal(total_penalty), Decimal(total_value))
    if capped:
        verdict = "penalty_exposure_capped"
    elif penalty_share >= 2:
        verdict = "penalty_exposure_material"
    else:
        verdict = "penalty_exposure_light"
    return verdict, { "orders": orders,
        "total_order_value_cents": total_value,
        "total_penalty_cents": total_penalty,
        "penalty_share_pct": penalty_share,
        "capped_orders": capped,
        "largest_penalty_cents": max(penalties),
        "mean_weeks_late": v.quantize(Decimal(sum(weeks_late)) / orders),
    }


@C("terms_days:t values_cents:t long_terms_days:i=60")
def buyer_terms_spread(values: Values) -> CalcResult:
    """Buyer payment terms weighted by the value riding on them.

    A simple mean of terms days treats a small buyer on ninety days
    like the main buyer on thirty; weighting by order value states
    the terms the cash book actually waits under, and the long-terms
    value share names the tail financing the factory.
    """
    terms = values.int_list("terms_days")
    buyer_values = values.int_list("values_cents")
    buyers = paired_lengths(terms, buyer_values, "terms_days/values_cents")
    long_days = values.positive_int("long_terms_days")
    if any(value <= 0 for value in buyer_values):
        raise out_of_range("values_cents entries must be positive", field="values_cents")
    total_value = sum(buyer_values)
    weighted = Decimal(sum(day * value for day, value in zip(terms, buyer_values, strict=True)))
    weighted_terms = weighted / total_value
    long_value = sum(value for day, value in zip(terms, buyer_values, strict=True)
                     if day > long_days)
    long_share = pct(Decimal(long_value), Decimal(total_value))
    if long_share >= 20:
        verdict = "buyer_terms_long_heavy"
    elif weighted_terms > 45:
        verdict = "buyer_terms_extended"
    else:
        verdict = "buyer_terms_standard"
    return verdict, { "buyers": buyers,
        "total_value_cents": total_value,
        "weighted_terms_days": v.quantize(weighted_terms),
        "shortest_terms_days": min(terms),
        "longest_terms_days": max(terms),
        "long_terms_value_cents": long_value,
        "long_terms_value_share_pct": long_share,
    }


@C("buyer_order_counts:t repeat_min_orders:i=3")
def repeat_order_share(values: Values) -> CalcResult:
    """Orders per buyer split into repeat and single-order buyers.

    A book of many buyers ordering once is a sales treadmill; the
    share of orders coming from buyers past the repeat threshold
    states how much of the programme renews itself, and the
    single-order count prices the churn behind the headline.
    """
    counts = values.int_list("buyer_order_counts")
    repeat_min = values.positive_int("repeat_min_orders")
    if any(count <= 0 for count in counts):
        raise out_of_range("buyer_order_counts entries must be positive",
                            field="buyer_order_counts")
    total_orders = sum(counts)
    repeat_counts = [count for count in counts if count >= repeat_min]
    repeat_share = pct(Decimal(sum(repeat_counts)), Decimal(total_orders))
    if repeat_share >= 50:
        verdict = "repeat_order_led"
    elif repeat_counts:
        verdict = "repeat_order_mixed"
    else:
        verdict = "repeat_order_thin"
    return verdict, { "buyers": len(counts),
        "total_orders": total_orders,
        "repeat_buyers": len(repeat_counts),
        "repeat_orders": sum(repeat_counts),
        "repeat_order_share_pct": repeat_share,
        "single_order_buyers": sum(1 for count in counts if count == 1),
        "mean_orders_per_buyer": v.quantize(Decimal(total_orders) / len(counts)),
    }


@C("lead_days:t promised_days:i")
def order_lead_time_spread(values: Values) -> CalcResult:
    """Actual order lead days against the promised lead time.

    The mean can sit inside the promise while half the orders run
    past it; the over-promise share and the longest lead state the
    service buyers experience, and mean slack states the buffer
    the average order still carries.
    """
    lead = values.int_list("lead_days")
    promised = values.positive_int("promised_days")
    if any(days <= 0 for days in lead):
        raise out_of_range("lead_days entries must be positive", field="lead_days")
    mean_lead = Decimal(sum(lead)) / len(lead)
    over = sum(1 for days in lead if days > promised)
    over_share = pct(Decimal(over), Decimal(len(lead)))
    if over_share >= 25:
        verdict = "lead_time_overrun"
    elif over:
        verdict = "lead_time_tight"
    else:
        verdict = "lead_time_within"
    return verdict, { "orders": len(lead),
        "mean_lead_days": v.quantize(mean_lead),
        "median_lead_days": v.quantize(_order_median(lead)),
        "longest_lead_days": max(lead),
        "orders_over_promise": over,
        "over_promise_share_pct": over_share,
        "mean_slack_days": v.quantize(Decimal(promised) - mean_lead),
    }


@C("cancelled_quantities:t unit_price_cents:i sunk_bp:bp")
def cancellation_loss_profile(values: Values) -> CalcResult:
    """Cancelled order quantities priced into revenue and sunk cost.

    Lost revenue overstates the damage where fabric can be reused
    and understates it where trims are buyer-specific; the sunk
    share separates the two, and the largest cancellation share
    states whether one buyer decision caused the hole.
    """
    cancelled = values.int_list("cancelled_quantities")
    unit_price = values.positive_int("unit_price_cents")
    sunk_bp = values.integer("sunk_bp")
    if any(quantity <= 0 for quantity in cancelled):
        raise out_of_range("cancelled_quantities entries must be positive",
                            field="cancelled_quantities")
    total_quantity = sum(cancelled)
    lost_revenue = total_quantity * unit_price
    largest_share = pct(Decimal(max(cancelled)), Decimal(total_quantity))
    if largest_share >= 50:
        verdict = "cancellation_concentrated"
    elif len(cancelled) >= 4:
        verdict = "cancellation_spread"
    else:
        verdict = "cancellation_contained"
    return verdict, { "cancelled_orders": len(cancelled),
        "cancelled_quantity": total_quantity,
        "lost_revenue_cents": lost_revenue,
        "sunk_cost_cents": ceil(Decimal(lost_revenue * sunk_bp) / 10_000),
        "largest_cancellation_quantity": max(cancelled),
        "largest_cancellation_share_pct": largest_share,
        "mean_cancelled_quantity": v.quantize(Decimal(total_quantity) / len(cancelled)),
    }


@C("order_values_cents:t deposits_cents:t min_cover_bp:bp=3000")
def deposit_cover_ladder(values: Values) -> CalcResult:
    """Deposits held per order against a minimum cover share.

    Cover judged on totals lets one well-deposited order hide the
    order with nothing down; the shortfall is summed order by
    order against the minimum, so the cash still to collect before
    fabric is cut is stated exactly.
    """
    order_values = values.int_list("order_values_cents")
    deposits = values.int_list("deposits_cents")
    orders = paired_lengths(order_values, deposits, "order_values_cents/deposits_cents")
    min_cover_bp = values.integer("min_cover_bp")
    shortfall = 0
    undercovered = 0
    for value, deposit in zip(order_values, deposits, strict=True):
        required = ceil(Decimal(value * min_cover_bp) / 10_000)
        if deposit < required:
            undercovered += 1
            shortfall += required - deposit
    total_value = sum(order_values)
    total_deposits = sum(deposits)
    cover_share = pct(Decimal(total_deposits), Decimal(total_value))
    if undercovered:
        verdict = "deposit_cover_short"
    elif cover_share >= 50:
        verdict = "deposit_cover_strong"
    else:
        verdict = "deposit_cover_met"
    return verdict, { "orders": orders,
        "total_order_value_cents": total_value,
        "total_deposits_cents": total_deposits,
        "deposit_cover_pct": cover_share,
        "undercovered_orders": undercovered,
        "deposit_shortfall_cents": shortfall,
        "orders_without_deposit": sum(1 for deposit in deposits if deposit == 0),
    }


ORDER_DEPTH_CALCS = calcs_from(__name__)
