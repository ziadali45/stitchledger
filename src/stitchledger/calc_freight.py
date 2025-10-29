"""Freight and label arithmetic: demurrage, cutoffs, serials and truck fill."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range

C = grouped("planning")


@C("days_at_terminal:i free_days:i=7 base_rate_cents:m tier_after_days:i=7 tier_rate_cents:m")
def demurrage_cost(values: Values) -> CalcResult:
    """Container demurrage after free days, with a stepped daily rate.

    Carriers charge a base daily rate, then a higher tier once the box
    has sat beyond a threshold; the split is shown so the invoice can be
    checked line by line against the tariff.
    """
    demurrage_cost_days = values.positive_int("days_at_terminal")
    free = values.integer("free_days")
    base = Decimal(values.positive_int("base_rate_cents"))
    tier_after = values.positive_int("tier_after_days")
    tier = Decimal(values.positive_int("tier_rate_cents"))
    if free < 0:
        raise out_of_range("free_days cannot be negative", field="free_days")
    chargeable = max(demurrage_cost_days - free, 0)
    base_days = min(chargeable, tier_after)
    tier_days = chargeable - base_days
    demurrage_cost_total = base * base_days + tier * tier_days
    return "within_free_time" if chargeable == 0 else "chargeable", {
        "chargeable_days": chargeable,
        "base_days": base_days,
        "tier_days": tier_days,
        "demurrage_cents": ceil(demurrage_cost_total),
        "demurrage_usd": v.format_money(ceil(demurrage_cost_total)),
    }


@C(
    "volume_cbm container_cbm=67.7 container_rate_cents:m lcl_rate_cents_per_cbm:m",
    name="fcl-lcl-break-even",
)
def container_fill(values: Values) -> CalcResult:
    """Order volume against container capacity and the LCL break-even.

    Below the break-even volume, paying per cubic metre (LCL) beats a
    full container; above it the flat container rate wins even with
    empty space, which is the decision a booking actually makes.
    """
    volume = values.positive("volume_cbm")
    container_fill_capacity = values.positive("container_cbm")
    flat = Decimal(values.positive_int("container_rate_cents"))
    per_cbm = Decimal(values.positive_int("lcl_rate_cents_per_cbm"))
    containers = ceil(volume / container_fill_capacity)
    fcl_cost = flat * containers
    lcl_cost = per_cbm * volume
    return "fcl_cheaper" if fcl_cost <= lcl_cost else "lcl_cheaper", {
        "containers": containers,
        "fill_pct": pct(volume, container_fill_capacity * containers),
        "fcl_cents": ceil(fcl_cost),
        "lcl_cents": ceil(lcl_cost),
        "break_even_cbm": v.quantize(flat / per_cbm, "0.01"),
    }


@C("quantity:i packed:i days_to_cutoff:i demonstrated_daily_packing")
def cutoff_readiness(values: Values) -> CalcResult:
    """Packed share against days left to a vessel cutoff.

    Compares the packing rate still required with the demonstrated rate:
    a booking is only safe if the factory can pack the remainder at a
    rate it has actually sustained, not a hoped-for one.
    """
    cutoff_readiness_quantity = values.positive_int("quantity")
    packed = values.integer("packed")
    days_left = values.integer("days_to_cutoff")
    demonstrated = values.positive("demonstrated_daily_packing")
    if packed < 0 or packed > cutoff_readiness_quantity:
        raise out_of_range("packed must be within 0..quantity", field="packed")
    remaining = cutoff_readiness_quantity - packed
    required = Decimal(remaining) / days_left if days_left > 0 else Decimal(remaining)
    return "ready" if remaining == 0 else ("on_pace" if required <= demonstrated else "behind"), {
        "remaining": remaining,
        "packed_pct": pct(Decimal(packed), Decimal(cutoff_readiness_quantity)),
        "required_daily_packing": v.quantize(required, "0.01"),
        "days_needed_at_demonstrated": ceil(Decimal(remaining) / demonstrated) if remaining else 0,
    }


@C("cartons:i carton_cbm carton_kg truck_cbm truck_kg")
def truck_fill(values: Values) -> CalcResult:
    """Truck loads by both volume and weight, whichever binds first.

    Garments cube out before they weigh out on sea freight but the
    reverse happens with denim; the binding constraint is named.
    """
    cartons = values.positive_int("cartons")
    carton_cbm = values.positive("carton_cbm")
    carton_kg = values.positive("carton_kg")
    truck_cbm = values.positive("truck_cbm")
    truck_kg = values.positive("truck_kg")
    by_volume = ceil(Decimal(cartons) * carton_cbm / truck_cbm)
    by_weight = ceil(Decimal(cartons) * carton_kg / truck_kg)
    trucks = max(by_volume, by_weight)
    return "planned", {
        "trucks_by_volume": by_volume,
        "trucks_by_weight": by_weight,
        "trucks": trucks,
        "binding": "volume" if by_volume >= by_weight else "weight",
        "last_truck_fill_pct": pct(Decimal(cartons) * carton_cbm, truck_cbm * trucks),
    }


@C(
    "cartons:i storage_cents_per_carton_day:i days_to_next_sailing:i rebooking_cents:i=0 "
    "order_value_cents:i penalty_bp:bp=0"
)
def rollover_cost(values: Values) -> CalcResult:
    """Cost of missing a vessel: storage, rebooking and late penalty.

    Rollover is priced per day until the next sailing plus the
    contractual penalty the delay triggers, which is the number that
    justifies air-freighting part of the order instead.
    """
    cartons = values.positive_int("cartons")
    storage_per_day = Decimal(values.positive_int("storage_cents_per_carton_day"))
    rollover_cost_days = values.positive_int("days_to_next_sailing")
    rebooking = Decimal(values.integer("rebooking_cents"))
    order_value = Decimal(values.positive_int("order_value_cents"))
    penalty_bp = values.bp_frac("penalty_bp")
    if rebooking < 0:
        raise out_of_range("rebooking cannot be negative")
    storage = Decimal(cartons) * storage_per_day * rollover_cost_days
    penalty = order_value * penalty_bp
    return "costed", {
        "storage_cents": ceil(storage),
        "penalty_cents": ceil(penalty),
        "total_rollover_cents": ceil(storage + rebooking + penalty),
    }


C.models(
    "transit-buffer|transit_days:i customs_days:i=3 buffer_days:i=2 days_until_instore:i|"
    "transit:positive_int:transit_days,customs:integer:customs_days,"
    "buffer_days:integer:buffer_days,days_until_instore:integer:days_until_instore|"
    "!2:out_of_range:customs and buffer days cannot be negative:min(customs, buffer_days) < 0;"
    "lead=transit + customs + buffer_days;slack=days_until_instore - lead|safe misses_instore "
    "slack >= 0|required_lead_days=lead;slack_days=slack;latest_departure_in_days=slack|Latest "
    "safe departure against a buyer in-store date.~Works backwards from the in-store date "
    "through transit, customs and a safety buffer, the slack against the planned ETD decides "
    "whether the booking protects the date or already misses it.",
    "port-cutoff-slack|ready_in_hours transit_hours buffer_hours cutoff_in_hours "
    "sailing_interval_days:i=7|ready_in_hours:decimal:ready_in_hours,"
    "transit_hours:positive:transit_hours,buffer_hours:decimal:buffer_hours,"
    "cutoff_in_hours:decimal:cutoff_in_hours,"
    "sailing_interval_days:positive_int:sailing_interval_days|!2:out_of_range:hours cannot be "
    "negative:min(ready_in_hours, buffer_hours, cutoff_in_hours) < 0;arrival=ready_in_hours + "
    "transit_hours + buffer_hours;slack=cutoff_in_hours - arrival|makes_vessel misses_cutoff "
    "slack >= 0|arrival_in_hours=v.quantize(arrival, '0.01');slack_hours=v.quantize(slack, "
    "'0.01');rollover_days=0 if slack >= 0 else sailing_interval_days|Slack between factory "
    "ready time and port cutoff with transit.~Ready time plus road transit plus documentation "
    "buffer must land before cutoff, negative slack is a missed vessel, priced in days of "
    "rollover to the next sailing.",
    "shipment-window|window_start_day:i window_end_day:i transit_min_days:i transit_max_days:i|"
    "window_start:integer:window_start_day,window_end:integer:window_end_day,"
    "transit_min:positive_int:transit_min_days,transit_max:positive_int:transit_max_days|"
    "!2:out_of_range:window and transit ranges must be ordered:window_end < window_start or "
    "transit_max < transit_min;earliest_ship=window_start - transit_min;latest_ship=window_end "
    "- transit_max|feasible infeasible latest_ship >= earliest_ship|"
    "earliest_ship_day=earliest_ship;latest_ship_day=latest_ship;ship_window_days=latest_ship "
    "- earliest_ship|Earliest and latest ship dates inside a buyer delivery window.~Transit "
    "variability eats the window from both ends: ship too early and goods wait at destination, "
    "too late and the window closes before arrival.",
    "material-lead-risk|late_probability_bp:bp late_days slack_days|"
    "late_bp:bp_frac:late_probability_bp,late_days:positive:late_days,"
    "slack_days:decimal:slack_days|!2:out_of_range:slack cannot be negative:slack_days < 0;"
    "expected=late_bp * late_days|covered exposed slack_days >= expected|"
    "expected_delay_days=v.quantize(expected, '0.01');slack_days=v.quantize(slack_days, "
    "'0.01');buffer_shortfall_days=v.quantize(max(expected - slack_days, Decimal(0)), '0.01')|"
    "Probability-weighted delay from material lead-time variability.~Expected delay is late "
    "probability times late days, the buffer that covers it is stated against the TNA slack "
    "actually held.",
)

FREIGHT_CALCS: tuple[Calc, ...] = C.calcs
