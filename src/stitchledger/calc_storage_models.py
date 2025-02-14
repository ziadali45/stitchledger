"""Storage arithmetic: rack slots, pick faces, dock doors, forklifts, stack crush, space
cost, inventory accuracy, cycle counts."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("planning")


@C("bays:i levels:i positions_per_level:i utilisation_bp:bp=8500")
def rack_slot_capacity(values: Values) -> dict[str, object]:
    """Pallet positions in a rack run and the usable share at utilisation.

    A warehouse run at 100% slot utilisation cannot put away: the
    next pallet has nowhere to go. Usable capacity at the stated
    utilisation is the planning figure; the honeycomb loss between
    nominal and usable slots is stated, not hidden.
    """
    bays = values.positive_int("bays")
    levels = values.positive_int("levels")
    positions = values.positive_int("positions_per_level")
    utilisation = values.bp_frac("utilisation_bp")
    if utilisation <= 0 or utilisation > 1:
        raise out_of_range("utilisation_bp must be within 1..10000", field="utilisation_bp")
    nominal = bays * levels * positions
    usable = int(Decimal(nominal) * utilisation)
    return verdict_payload(
        "congested"
        if utilisation > Decimal("0.92")
        else "workable"
        if utilisation >= Decimal("0.75")
        else "underused",
        nominal_slots=nominal,
        usable_slots=usable,
        honeycomb_loss_slots=nominal - usable,
        slots_per_bay=levels * positions,
    )


@C("daily_picks:i pick_face_capacity:i lead_hours replenishment_minutes=15")
def pick_face_replenishment(values: Values) -> dict[str, object]:
    """Pick-face replenishments per day and safety stock for lead time.

    The pick face empties at the daily pick rate; replenishment
    count is picks over face capacity, and safety stock covers
    demand during the replenishment lead time so pickers never wait
    at an empty face. Labour minutes make the replenishment workload
    a roster number, not an interruption.
    """
    daily_picks = values.positive_int("daily_picks")
    capacity = values.positive_int("pick_face_capacity")
    lead_hours = values.positive("lead_hours")
    minutes_each = values.positive("replenishment_minutes")
    replenishments = ceil(Decimal(daily_picks) / capacity)
    hourly_rate = Decimal(daily_picks) / 8
    safety = ceil(hourly_rate * lead_hours)
    return {
        "replenishments_per_day": replenishments,
        "picks_per_hour": v.quantize(hourly_rate),
        "safety_stock_units": safety,
        "reorder_point_units": safety,
        "replenishment_labour_minutes": v.quantize(replenishments * minutes_each, "0.1"),
        "face_cover_hours": v.quantize(Decimal(capacity) / hourly_rate),
    }


@C("doors:i unload_minutes shift_minutes=480 utilisation_bp:bp=8500")
def dock_door_throughput(values: Values) -> dict[str, object]:
    """Trailers per day across dock doors at planned utilisation.

    Door capacity is shift minutes over unload minutes per trailer;
    planned utilisation leaves room for late arrivals and paperwork.
    The gap between theoretical and planned trailers is the buffer
    a carrier appointment schedule can actually promise against.
    """
    doors = values.positive_int("doors")
    unload = values.positive("unload_minutes")
    shift = values.positive("shift_minutes")
    utilisation = values.bp_frac("utilisation_bp")
    if utilisation <= 0 or utilisation > 1:
        raise out_of_range("utilisation_bp must be within 1..10000", field="utilisation_bp")
    theoretical = Decimal(doors) * shift / unload
    planned = theoretical * utilisation
    return {
        "theoretical_trailers_per_day": v.quantize(theoretical),
        "planned_trailers_per_day": v.quantize(planned),
        "whole_trailers_per_day": int(planned),
        "door_minutes_per_day": v.quantize(Decimal(doors) * shift, "0.1"),
        "buffer_trailers": v.quantize(theoretical - planned),
    }


@C("moves_per_hour cycle_minutes utilisation_bp:bp=8000 shift_hours=8")
def forklift_fleet_size(values: Values) -> dict[str, object]:
    """Forklifts required for a move rate at a stated cycle time.

    One truck completes sixty over cycle-minutes moves per hour;
    utilisation discounts charging, breaks and waiting. The fleet
    rounds up -- a fractional truck is a queue -- and the spare
    capacity at the rounded fleet is stated so the rounding cost
    is visible before purchase or hire.
    """
    moves = values.positive("moves_per_hour")
    cycle = values.positive("cycle_minutes")
    utilisation = values.bp_frac("utilisation_bp")
    shift_hours = values.positive("shift_hours")
    if utilisation <= 0 or utilisation > 1:
        raise out_of_range("utilisation_bp must be within 1..10000", field="utilisation_bp")
    per_truck = Decimal(60) / cycle * utilisation
    exact = moves / per_truck
    fleet = ceil(exact)
    return {
        "moves_per_truck_hour": v.quantize(per_truck),
        "exact_trucks": v.quantize(exact, "0.001"),
        "fleet_trucks": fleet,
        "spare_moves_per_hour": v.quantize(Decimal(fleet) * per_truck - moves),
        "moves_per_shift": v.quantize(moves * shift_hours, "0.1"),
    }


@C("carton_gross_kg crush_strength_kg safety_factor=3")
def carton_stack_crush(values: Values) -> dict[str, object]:
    """Maximum carton stack layers from crush strength and safety factor.

    Box compression strength is measured dry and new; humidity,
    dwell time and misalignment derate it, which the safety factor
    carries. Layers are the derated strength over carton weight,
    plus the bottom carton itself. A stack plan above this crushes
    the bottom layer slowly enough to look like a quality escape.
    """
    gross = values.positive("carton_gross_kg")
    strength = values.positive("crush_strength_kg")
    factor = values.positive("safety_factor")
    derated = strength / factor
    layers_above = int(derated / gross)
    return verdict_payload(
        "stackable"
        if layers_above >= 2
        else "single_layer_only"
        if layers_above == 1
        else "do_not_stack",
        derated_strength_kg=v.quantize(derated),
        layers_above_bottom=layers_above,
        max_stack_layers=layers_above + 1,
        bottom_load_kg=v.quantize(gross * layers_above),
        load_share_of_strength_pct=pct(gross * layers_above, strength),
    )


@C("area_m2 rent_cents_per_m2_month:m pallet_positions:i cartons_per_month:i")
def warehouse_space_cost(values: Values) -> dict[str, object]:
    """Warehouse rent in exact cents per pallet position and per carton.

    Rent is area times rate; dividing by pallet positions prices
    storage, dividing by monthly cartons prices throughput. Both
    denominators matter: a cheap building with slow turns can cost
    more per carton than a dear building that flows.
    """
    area = values.positive("area_m2")
    rate_cents = Decimal(values.integer("rent_cents_per_m2_month"))
    positions = values.positive_int("pallet_positions")
    cartons = values.positive_int("cartons_per_month")
    monthly = (area * rate_cents).quantize(Decimal("1"))
    return {
        "monthly_rent_cents": int(monthly),
        "annual_rent_cents": int(monthly * 12),
        "cents_per_pallet_position_month": v.quantize(monthly / positions),
        "cents_per_carton": v.quantize(monthly / cartons),
        "m2_per_pallet_position": v.quantize(area / positions),
    }


@C("book_quantity:i counted_quantity:i unit_cost_cents:m tolerance_bp:bp=100")
def inventory_accuracy_adjustment(values: Values) -> dict[str, object]:
    """Cycle-count variance quantity, percent and exact cent value.

    Variance is counted minus book; the value leg is integer cents
    so the adjustment posts to the ledger without rounding debate.
    Tolerance is basis points of book quantity: inside it the count
    confirms the book, outside it the location gets recounted and
    the shrinkage or overage is investigated, not just adjusted.
    """
    book = values.positive_int("book_quantity")
    counted = values.integer("counted_quantity")
    unit_cost = values.integer("unit_cost_cents")
    tolerance = values.bp_frac("tolerance_bp")
    if counted < 0:
        raise out_of_range("counted_quantity must not be negative", field="counted_quantity")
    variance = counted - book
    variance_pct = pct(Decimal(abs(variance)), Decimal(book))
    within = Decimal(abs(variance)) <= Decimal(book) * tolerance
    return verdict_payload(
        "within_tolerance" if within else "shrinkage" if variance < 0 else "overage",
        variance_units=variance,
        variance_pct=variance_pct,
        adjustment_cents=variance * unit_cost,
        accuracy_pct=pct(Decimal(book - abs(variance)), Decimal(book)),
    )


@C("skus:i counts_per_day:i a_share_bp:bp=2000 counts_per_year_a:i=4")
def cycle_count_plan(values: Values) -> dict[str, object]:
    """Cycle-count cadence: days to count all SKUs and A-item load.

    A-items (the stated share of SKUs) count the stated times per
    year; the rest count once. Daily count capacity turns that
    annual workload into counter-days, which is the roster cost of
    inventory accuracy stated before the programme is promised.
    """
    skus = values.positive_int("skus")
    per_day = values.positive_int("counts_per_day")
    a_share = values.bp_frac("a_share_bp")
    a_counts = values.positive_int("counts_per_year_a")
    if a_share > 1:
        raise out_of_range("a_share_bp must be within 10000", field="a_share_bp")
    a_skus = ceil(Decimal(skus) * a_share)
    annual_counts = a_skus * a_counts + (skus - a_skus)
    return {
        "a_skus": a_skus,
        "other_skus": skus - a_skus,
        "annual_counts": annual_counts,
        "counter_days_per_year": v.quantize(Decimal(annual_counts) / per_day),
        "days_to_count_all_once": v.quantize(Decimal(skus) / per_day),
        "counts_per_working_day": v.quantize(Decimal(annual_counts) / 250),
    }


STORAGE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
