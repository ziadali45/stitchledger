"""Warehouse flow arithmetic: putaway travel, picking waves, dimensional weight, pallet
layers, trailer cube, returns capacity."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("planning")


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


FLOW_MODEL_CALCS: tuple[Calc, ...] = C.calcs
