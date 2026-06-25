"""Warehouse depth: slots, pick faces, putaway and count variance.

A warehouse total hides where it jams: the slot row already full,
the pick face two days from empty, the putaway backlog ageing in
the aisle. Each model states its list inputs and answers in exact
Decimal units, days or percents, with its verdict threshold in the
body.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, ceil, paired_lengths, pct
from stitchledger.engine import planning as C
from stitchledger.errors import out_of_range


@C("slot_capacities:t slot_used:t")
def bin_slot_utilisation(values: Values) -> CalcResult:
    """Used units per bin slot against each slot's own capacity.

    A half-full warehouse can still refuse the next roll when the
    free space sits in slots too small for it; full and empty slots
    are counted beside the aggregate fill so fragmentation is named.
    """
    capacities = values.int_list("slot_capacities")
    used = values.int_list("slot_used")
    slots = paired_lengths(capacities, used, "slot_capacities/slot_used")
    if any(capacity <= 0 for capacity in capacities):
        raise out_of_range("slot_capacities entries must be positive", field="slot_capacities")
    if any(unit < 0 for unit in used):
        raise out_of_range("slot_used entries must not be negative", field="slot_used")
    overfilled = sum(1 for cap, unit in zip(capacities, used, strict=True) if unit > cap)
    if overfilled:
        raise out_of_range("slot_used cannot exceed slot capacity", field="slot_used")
    fill = pct(Decimal(sum(used)), Decimal(sum(capacities)))
    full_slots = sum(1 for cap, unit in zip(capacities, used, strict=True) if unit == cap)
    if fill >= 90:
        slot_verdict = "slots_saturated"
    elif fill >= 75:
        slot_verdict = "slots_tight"
    else:
        slot_verdict = "slots_roomy"
    return slot_verdict, { "slots": slots, "capacity_units": sum(capacities),
        "used_units": sum(used),
        "free_units": sum(capacities) - sum(used),
        "fill_pct": fill,
        "full_slots": full_slots,
        "empty_slots": sum(1 for unit in used if unit == 0),
        "largest_free_slot": max(cap - unit for cap, unit in zip(capacities, used, strict=True)),
    }


@C("pick_quantities:t daily_picks:t min_cover_days:i=2")
def pick_face_days_cover(values: Values) -> CalcResult:
    """Pick-face stock per SKU against its own daily pick rate.

    Aggregate cover flatters the face that empties tomorrow while a
    slow SKU sits deep; the shortest cover and the faces under the
    stated minimum name the replenishment work, not the average.
    """
    quantities = values.int_list("pick_quantities")
    daily = values.int_list("daily_picks")
    faces = paired_lengths(quantities, daily, "pick_quantities/daily_picks")
    minimum = values.positive_int("min_cover_days")
    if any(rate <= 0 for rate in daily):
        raise out_of_range("daily_picks entries must be positive", field="daily_picks")
    covers = [Decimal(qty) / rate for qty, rate in zip(quantities, daily, strict=True)]
    short_faces = sum(1 for cover in covers if cover < minimum)
    if short_faces:
        face_verdict = "pick_faces_short"
    elif min(covers) < minimum * 2:
        face_verdict = "pick_faces_watch"
    else:
        face_verdict = "pick_faces_covered"
    return face_verdict, { "faces": faces, "total_pick_quantity": sum(quantities),
        "total_daily_picks": sum(daily),
        "shortest_cover_days": v.quantize(min(covers)),
        "mean_cover_days": v.quantize(sum(covers, Decimal(0)) / faces),
        "faces_below_minimum": short_faces,
        "aggregate_cover_days": v.quantize(Decimal(sum(quantities)) / sum(daily)),
    }


@C("backlog_units:t backlog_age_days:t putaway_per_day:i")
def putaway_backlog_age(values: Values) -> CalcResult:
    """Putaway backlog units weighted by how long each lot has waited.

    A backlog counted in units alone cannot tell fresh receipts
    from stock stranded since last week; the unit-weighted age and
    the days to clear at the stated rate price the aisle blockage.
    """
    units = values.int_list("backlog_units")
    ages = values.int_list("backlog_age_days")
    lots = paired_lengths(units, ages, "backlog_units/backlog_age_days")
    rate = values.positive_int("putaway_per_day")
    if any(unit <= 0 for unit in units):
        raise out_of_range("backlog_units entries must be positive", field="backlog_units")
    weighted_age = Decimal(sum(u * a for u, a in zip(units, ages, strict=True))) / sum(units)
    aged_units = sum(u for u, a in zip(units, ages, strict=True) if a >= 3)
    clear_days = Decimal(sum(units)) / rate
    if weighted_age >= 3:
        backlog_verdict = "putaway_backlog_aged"
    elif clear_days > 2:
        backlog_verdict = "putaway_backlog_building"
    else:
        backlog_verdict = "putaway_backlog_current"
    return backlog_verdict, { "lots": lots, "backlog_units": sum(units),
        "weighted_age_days": v.quantize(weighted_age),
        "oldest_lot_age_days": max(ages),
        "units_aged_3_days": aged_units,
        "aged_share_pct": pct(Decimal(aged_units), Decimal(sum(units))),
        "days_to_clear": v.quantize(clear_days),
    }


@C("counted_quantities:t book_quantities:t")
def cycle_count_variance(values: Values) -> CalcResult:
    """Cycle-counted quantities against the book, SKU by SKU.

    Net variance near zero can hide equal over- and under-counts
    that both break picking; gross variance and exact-match share
    state record accuracy the net figure conceals.
    """
    counted = values.int_list("counted_quantities")
    book = values.int_list("book_quantities")
    skus = paired_lengths(counted, book, "counted_quantities/book_quantities")
    if sum(book) <= 0:
        raise out_of_range("book_quantities must total above zero", field="book_quantities")
    deltas = [seen - stated for seen, stated in zip(counted, book, strict=True)]
    gross = sum(abs(delta) for delta in deltas)
    exact = sum(1 for delta in deltas if delta == 0)
    accuracy = pct(Decimal(exact), Decimal(skus))
    if accuracy >= 95:
        count_verdict = "count_accurate"
    elif accuracy >= 85:
        count_verdict = "count_drifting"
    else:
        count_verdict = "count_unreliable"
    return count_verdict, { "skus": skus, "counted_units": sum(counted),
        "book_units": sum(book),
        "net_variance_units": sum(deltas),
        "gross_variance_units": gross,
        "gross_variance_pct": pct(Decimal(gross), Decimal(sum(book))),
        "exact_match_skus": exact,
        "record_accuracy_pct": accuracy,
        "over_count_skus": sum(1 for delta in deltas if delta > 0),
        "under_count_skus": sum(1 for delta in deltas if delta < 0),
    }


@C("bay_loads_kg:t bay_limit_kg")
def rack_bay_load_profile(values: Values) -> CalcResult:
    """Rack bay loads against the per-bay weight limit.

    Total rack weight says nothing about the one bay carrying past
    its beam rating; overloaded bays and the thinnest headroom are
    the safety answer, the mean load only context.
    """
    loads = values.decimal_list("bay_loads_kg")
    limit = values.positive("bay_limit_kg")
    overloaded = [load for load in loads if load > limit]
    headrooms = [limit - load for load in loads]
    if overloaded:
        bay_verdict = "bays_overloaded"
    elif min(headrooms) * 10 < limit:
        bay_verdict = "bays_near_limit"
    else:
        bay_verdict = "bays_within_limit"
    return bay_verdict, { "bays": len(loads),
        "total_load_kg": v.quantize(sum(loads, Decimal(0))),
        "mean_load_kg": v.quantize(sum(loads, Decimal(0)) / len(loads)),
        "heaviest_bay_kg": v.quantize(max(loads)),
        "overloaded_bays": len(overloaded),
        "overload_kg": v.quantize(sum((load - limit for load in overloaded), Decimal(0))),
        "thinnest_headroom_kg": v.quantize(min(headrooms)),
        "mean_utilisation_pct": pct(sum(loads, Decimal(0)), limit * len(loads)),
    }


@C("bin_levels:t reorder_points:t pack_sizes:t")
def trim_bin_replenishment_wave(values: Values) -> CalcResult:
    """Trim bin levels against reorder points, in supplier pack sizes.

    Bins below reorder point need whole packs, not the exact
    shortfall; the wave states packs to order and the overstock
    pack rounding creates, so stores can stage one replenishment.
    """
    levels = values.int_list("bin_levels")
    reorder = values.int_list("reorder_points")
    packs = values.int_list("pack_sizes")
    bins = paired_lengths(levels, reorder, "bin_levels/reorder_points")
    paired_lengths(levels, packs, "bin_levels/pack_sizes")
    if any(pack <= 0 for pack in packs):
        raise out_of_range("pack_sizes entries must be positive", field="pack_sizes")
    shortfalls = [max(point - level, 0) for level, point in zip(levels, reorder, strict=True)]
    packs_needed = [
        ceil(Decimal(short) / pack) if short else 0
        for short, pack in zip(shortfalls, packs, strict=True)
    ]
    ordered_units = sum(n * pack for n, pack in zip(packs_needed, packs, strict=True))
    below = sum(1 for short in shortfalls if short > 0)
    if below * 2 >= bins:
        wave_verdict = "replenishment_wave_large"
    elif below:
        wave_verdict = "replenishment_wave_due"
    else:
        wave_verdict = "replenishment_none_due"
    return wave_verdict, { "bins": bins, "bins_below_reorder": below,
        "shortfall_units": sum(shortfalls),
        "packs_to_order": sum(packs_needed),
        "ordered_units": ordered_units,
        "pack_rounding_units": ordered_units - sum(shortfalls),
        "empty_bins": sum(1 for level in levels if level == 0),
    }


WAREHOUSE_DEPTH_CALCS = calcs_from(__name__)
