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
from stitchledger.engine import CalcResult, Values, calcs_from, paired_lengths, pct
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


ORDER_DEPTH_CALCS = calcs_from(__name__)
