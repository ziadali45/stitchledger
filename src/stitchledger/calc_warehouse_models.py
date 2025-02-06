"""Warehouse arithmetic: racking, picking, doors, forklifts and returns.

Container and carton planning live with logistics; these models
judge the building the cartons wait in. Slot capacity at a stated
utilisation, pick-face replenishment, dock-door and forklift
capacity, carton stack crush limits, space cost per pallet and per
carton, inventory accuracy variance in exact cents, cycle-count
cadence, putaway travel, picking waves, dimensional-weight divisor
comparison, pallet layer orientation, trailer cube against payload,
and returns processing capacity. Money is integer cents throughout.
"""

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


@C("avg_travel_m putaways_per_day:i forklift_speed_m_per_minute=120 handling_minutes=1")
def putaway_travel_distance(values: Values) -> dict[str, object]:
    """Daily putaway travel kilometres and forklift minutes.

    Travel is round-trip distance per putaway; handling minutes per
    pallet (pick, place, scan) usually exceed driving time at short
    distances, so the split shows whether slotting (shorter travel)
    or handling discipline is the lever worth pulling.
    """
    travel = values.positive("avg_travel_m")
    putaways = values.positive_int("putaways_per_day")
    speed = values.positive("forklift_speed_m_per_minute")
    handling = values.decimal("handling_minutes")
    round_trip_m = travel * 2 * putaways
    driving_minutes = round_trip_m / speed
    handling_minutes = handling * putaways
    return {
        "travel_km_per_day": v.quantize(round_trip_m / 1000, "0.001"),
        "driving_minutes": v.quantize(driving_minutes, "0.1"),
        "handling_minutes": v.quantize(handling_minutes, "0.1"),
        "total_minutes": v.quantize(driving_minutes + handling_minutes, "0.1"),
        "driving_share_pct": pct(driving_minutes, driving_minutes + handling_minutes),
    }


@C("orders:i lines_per_order picks_per_hour_per_picker:i pickers:i")
def order_picking_wave(values: Values) -> dict[str, object]:
    """Picking wave hours from order lines, picker rate and headcount.

    Lines are the work unit, not orders: a wave of multi-line orders
    takes proportionally longer. Picker-hours state the labour the
    wave consumes even when headcount compresses the clock time.
    """
    orders = values.positive_int("orders")
    lines_per_order = values.positive("lines_per_order")
    rate = values.positive_int("picks_per_hour_per_picker")
    pickers = values.positive_int("pickers")
    total_lines = Decimal(orders) * lines_per_order
    picker_hours = total_lines / rate
    return {
        "total_lines": v.quantize(total_lines, "0.1"),
        "picker_hours": v.quantize(picker_hours),
        "wave_hours": v.quantize(picker_hours / pickers),
        "lines_per_hour_team": rate * pickers,
        "orders_per_picker_hour": v.quantize(Decimal(rate) / lines_per_order),
    }


@C("length_cm width_cm height_cm actual_kg divisor_a=5000 divisor_b=6000")
def carton_dim_weight_compare(values: Values) -> dict[str, object]:
    """Dimensional weight under two carrier divisors, chargeable each.

    Air carriers divide cubic centimetres by 5000 or 6000 depending
    on contract; the same carton charges differently, and the
    saving per carton times volume is a contract negotiation number.
    Chargeable weight is the greater of actual and dimensional.
    """
    length = values.positive("length_cm")
    width = values.positive("width_cm")
    height = values.positive("height_cm")
    actual = values.positive("actual_kg")
    divisor_a = values.positive("divisor_a")
    divisor_b = values.positive("divisor_b")
    volume = length * width * height
    dim_a = volume / divisor_a
    dim_b = volume / divisor_b
    chargeable_a = max(actual, dim_a)
    chargeable_b = max(actual, dim_b)
    return verdict_payload(
        "dimensional" if dim_a > actual else "actual_weight",
        volume_cm3=v.quantize(volume, "0.1"),
        dim_weight_a_kg=v.quantize(dim_a, "0.001"),
        dim_weight_b_kg=v.quantize(dim_b, "0.001"),
        chargeable_a_kg=v.quantize(chargeable_a, "0.001"),
        chargeable_b_kg=v.quantize(chargeable_b, "0.001"),
        saving_kg_per_carton=v.quantize(chargeable_a - chargeable_b, "0.001"),
    )


@C("pallet_length_cm pallet_width_cm carton_length_cm carton_width_cm")
def pallet_layer_orientation(values: Values) -> dict[str, object]:
    """Cartons per pallet layer in each orientation, best first.

    Rotating the carton ninety degrees changes how the layer tiles;
    the better orientation and its area utilisation are stated, with
    overhang refused by construction -- a carton larger than the
    pallet in both orientations is unusable input, not zero layers.
    """
    pallet_length = values.positive("pallet_length_cm")
    pallet_width = values.positive("pallet_width_cm")
    carton_length = values.positive("carton_length_cm")
    carton_width = values.positive("carton_width_cm")
    straight = int(pallet_length / carton_length) * int(pallet_width / carton_width)
    rotated = int(pallet_length / carton_width) * int(pallet_width / carton_length)
    if straight == 0 and rotated == 0:
        raise out_of_range("carton exceeds pallet footprint in both orientations")
    best = max(straight, rotated)
    pallet_area = pallet_length * pallet_width
    used_area = carton_length * carton_width * best
    return verdict_payload(
        "rotated" if rotated > straight else "straight",
        straight_per_layer=straight,
        rotated_per_layer=rotated,
        best_per_layer=best,
        area_utilisation_pct=pct(used_area, pallet_area),
        overhang_free=True,
    )


@C("trailer_cbm carton_cbm cartons:i carton_kg payload_kg")
def trailer_cube_utilisation(values: Values) -> dict[str, object]:
    """Trailer cube and payload utilisation, naming the binding limit.

    Light garment cartons cube out long before they weigh out; dense
    fabric cartons do the reverse. Both utilisations are stated and
    the limiting factor named, because the fix differs: bigger
    trailer for cube, split load for payload.
    """
    trailer_cbm = values.positive("trailer_cbm")
    carton_cbm = values.positive("carton_cbm")
    cartons = values.positive_int("cartons")
    carton_kg = values.positive("carton_kg")
    payload = values.positive("payload_kg")
    load_cbm = carton_cbm * cartons
    load_kg = carton_kg * cartons
    cube_pct = pct(load_cbm, trailer_cbm)
    weight_pct = pct(load_kg, payload)
    over = cube_pct > 100 or weight_pct > 100
    return verdict_payload(
        "overloaded" if over else "cube_limited" if cube_pct >= weight_pct else "weight_limited",
        load_cbm=v.quantize(load_cbm, "0.001"),
        cube_utilisation_pct=cube_pct,
        load_kg=v.quantize(load_kg, "0.1"),
        weight_utilisation_pct=weight_pct,
        cartons_by_cube=int(trailer_cbm / carton_cbm),
        cartons_by_weight=int(payload / carton_kg),
    )


@C("returns_per_day:i inspection_minutes staff:i shift_minutes=480 resellable_bp:bp=7000")
def returns_processing_capacity(values: Values) -> dict[str, object]:
    """Returns inspection capacity, daily backlog and resellable units.

    Returns arrive whether or not the bench is staffed; capacity is
    staff shift minutes over inspection minutes per return. A daily
    backlog compounds into the returns area, so the verdict names
    the shortfall in units per day, and resellable share states how
    much of the processed flow returns to stock.
    """
    returns = values.positive_int("returns_per_day")
    minutes_each = values.positive("inspection_minutes")
    staff = values.positive_int("staff")
    shift = values.positive("shift_minutes")
    resellable = values.bp_frac("resellable_bp")
    if resellable > 1:
        raise out_of_range("resellable_bp must be within 10000", field="resellable_bp")
    capacity = int(Decimal(staff) * shift / minutes_each)
    backlog = max(returns - capacity, 0)
    processed = min(returns, capacity)
    return verdict_payload(
        "backlog_growing" if backlog else "capacity_sufficient",
        capacity_per_day=capacity,
        backlog_per_day=backlog,
        staff_required=ceil(Decimal(returns) * minutes_each / shift),
        resellable_units_per_day=v.quantize(Decimal(processed) * resellable, "0.1"),
        utilisation_pct=pct(Decimal(returns), Decimal(capacity)) if capacity else None,
    )


WAREHOUSE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
