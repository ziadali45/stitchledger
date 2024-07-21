"""Freight and label arithmetic: demurrage, cutoffs, serials and truck fill."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    ceil,
    d,
    floor,
    grouped,
    i,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("planning")


def demurrage_cost(values: Values) -> dict[str, object]:
    """Container demurrage after free days, with a stepped daily rate.

    Carriers charge a base daily rate, then a higher tier once the box
    has sat beyond a threshold; the split is shown so the invoice can be
    checked line by line against the tariff.
    """
    days = positive_int(values, "days_at_terminal")
    free = i(values, "free_days")
    base = Decimal(positive_int(values, "base_rate_cents"))
    tier_after = positive_int(values, "tier_after_days")
    tier = Decimal(positive_int(values, "tier_rate_cents"))
    if free < 0:
        raise unusable("out_of_range", "free_days cannot be negative", field="free_days")
    chargeable = max(days - free, 0)
    base_days = min(chargeable, tier_after)
    tier_days = chargeable - base_days
    total = base * base_days + tier * tier_days
    return {
        "chargeable_days": chargeable,
        "base_days": base_days,
        "tier_days": tier_days,
        "demurrage_cents": ceil(total),
        "demurrage_usd": v.format_money(ceil(total)),
        "verdict": "within_free_time" if chargeable == 0 else "chargeable",
    }


def transit_buffer(values: Values) -> dict[str, object]:
    """Latest safe departure against a buyer in-store date.

    Works backwards from the in-store date through transit, customs and
    a safety buffer; the slack against the planned ETD decides whether
    the booking protects the date or already misses it.
    """
    transit = positive_int(values, "transit_days")
    customs = i(values, "customs_days")
    buffer_days = i(values, "buffer_days")
    days_until_instore = i(values, "days_until_instore")
    if min(customs, buffer_days) < 0:
        raise unusable("out_of_range", "customs and buffer days cannot be negative")
    lead = transit + customs + buffer_days
    slack = days_until_instore - lead
    return {
        "required_lead_days": lead,
        "slack_days": slack,
        "latest_departure_in_days": slack,
        "verdict": "safe" if slack >= 0 else "misses_instore",
    }


def container_fill(values: Values) -> dict[str, object]:
    """Order volume against container capacity and the LCL break-even.

    Below the break-even volume, paying per cubic metre (LCL) beats a
    full container; above it the flat container rate wins even with
    empty space, which is the decision a booking actually makes.
    """
    volume = positive(values, "volume_cbm")
    capacity = positive(values, "container_cbm")
    flat = Decimal(positive_int(values, "container_rate_cents"))
    per_cbm = Decimal(positive_int(values, "lcl_rate_cents_per_cbm"))
    containers = ceil(volume / capacity)
    fcl_cost = flat * containers
    lcl_cost = per_cbm * volume
    return {
        "containers": containers,
        "fill_pct": pct(volume, capacity * containers),
        "fcl_cents": ceil(fcl_cost),
        "lcl_cents": ceil(lcl_cost),
        "break_even_cbm": v.quantize(flat / per_cbm, "0.01"),
        "verdict": "fcl_cheaper" if fcl_cost <= lcl_cost else "lcl_cheaper",
    }


def cutoff_readiness(values: Values) -> dict[str, object]:
    """Packed share against days left to a vessel cutoff.

    Compares the packing rate still required with the demonstrated rate:
    a booking is only safe if the factory can pack the remainder at a
    rate it has actually sustained, not a hoped-for one.
    """
    quantity = positive_int(values, "quantity")
    packed = i(values, "packed")
    days_left = i(values, "days_to_cutoff")
    demonstrated = positive(values, "demonstrated_daily_packing")
    if packed < 0 or packed > quantity:
        raise unusable("out_of_range", "packed must be within 0..quantity", field="packed")
    remaining = quantity - packed
    required = Decimal(remaining) / days_left if days_left > 0 else Decimal(remaining)
    return {
        "remaining": remaining,
        "packed_pct": pct(Decimal(packed), Decimal(quantity)),
        "required_daily_packing": v.quantize(required, "0.01"),
        "days_needed_at_demonstrated": ceil(Decimal(remaining) / demonstrated) if remaining else 0,
        "verdict": "ready"
        if remaining == 0
        else ("on_pace" if required <= demonstrated else "behind"),
    }


def label_roll_usage(values: Values) -> dict[str, object]:
    """Label rolls needed for a print run including setup waste.

    Setup and calibration labels are consumed per roll change, so the
    roll count depends on usable labels per roll after waste, not the
    nominal roll size printed on the box.
    """
    labels = positive_int(values, "labels")
    per_roll = positive_int(values, "labels_per_roll")
    waste_bp = bp_frac(values, "waste_bp")
    if not 0 <= waste_bp < 1:
        raise unusable("out_of_range", "waste_bp must be within 0..9999", field="waste_bp")
    usable = floor(Decimal(per_roll) * (1 - waste_bp))
    if usable <= 0:
        raise unusable("out_of_range", "waste leaves no usable labels per roll")
    rolls = ceil(Decimal(labels) / Decimal(usable))
    return {
        "usable_per_roll": usable,
        "rolls": rolls,
        "labels_printed": rolls * per_roll,
        "waste_labels": rolls * per_roll - labels,
        "verdict": "planned",
    }


def serial_capacity(values: Values) -> dict[str, object]:
    """How long a serial range lasts at a stated daily label volume.

    Prefixes are finite: at a known daily carton volume the exhaustion
    date decides when a new prefix must be registered with the buyer.
    """
    start = positive_int(values, "start_serial")
    end = positive_int(values, "end_serial")
    daily = positive_int(values, "daily_labels")
    if end < start:
        raise unusable("out_of_range", "end_serial cannot precede start_serial")
    capacity = end - start + 1
    return {
        "capacity": capacity,
        "days_of_supply": capacity // daily,
        "remainder_labels": capacity % daily,
        "verdict": "ample" if capacity >= daily * 30 else "register_new_prefix",
    }


def print_waste(values: Values) -> dict[str, object]:
    """Misprint and reprint waste against the label budget.

    Reprints are not free serials: each reprinted carton label must
    void the original, so waste is reported as voided serials as well
    as cost.
    """
    printed = positive_int(values, "printed")
    misprints = i(values, "misprints")
    cost_each = Decimal(i(values, "cost_cents_per_label"))
    if misprints < 0 or misprints > printed or cost_each < 0:
        raise unusable("out_of_range", "misprints within printed; cost cannot be negative")
    return {
        "good_labels": printed - misprints,
        "waste_pct": pct(Decimal(misprints), Decimal(printed)),
        "voided_serials": misprints,
        "waste_cents": ceil(Decimal(misprints) * cost_each),
        "verdict": "within_budget" if misprints * 50 <= printed else "excess_waste",
    }


def hangtag_cost(values: Values) -> dict[str, object]:
    """Hangtag and ticket cost per garment across tag components.

    Buyer tickets, price stickers and string pins price separately;
    the per-garment total is what belongs in the costing sheet.
    """
    quantity = positive_int(values, "quantity")
    ticket = Decimal(i(values, "ticket_cents"))
    sticker = Decimal(i(values, "sticker_cents"))
    pin = Decimal(i(values, "pin_cents"))
    labour = Decimal(i(values, "labour_cents_per_garment"))
    if min(ticket, sticker, pin, labour) < 0:
        raise unusable("out_of_range", "component costs cannot be negative")
    per_garment = ticket + sticker + pin + labour
    return {
        "per_garment_cents": ceil(per_garment),
        "total_cents": ceil(per_garment * quantity),
        "total_usd": v.format_money(ceil(per_garment * quantity)),
        "verdict": "priced",
    }


def warehouse_space(values: Values) -> dict[str, object]:
    """Warehouse pallet positions for carton stock at a stacking height.

    Floor positions, not cubic metres, are what a warehouse rents;
    stacking height and aisle share turn carton volume into rent.
    """
    cartons = positive_int(values, "cartons")
    per_pallet = positive_int(values, "cartons_per_pallet")
    stack_levels = positive_int(values, "stack_levels")
    aisle_bp = bp_frac(values, "aisle_bp")
    if not 0 <= aisle_bp < 1:
        raise unusable("out_of_range", "aisle_bp must be within 0..9999")
    pallets = ceil(Decimal(cartons) / per_pallet)
    positions = ceil(Decimal(pallets) / stack_levels)
    gross_positions = ceil(Decimal(positions) / (1 - aisle_bp))
    return {
        "pallets": pallets,
        "floor_positions": positions,
        "gross_positions_with_aisles": gross_positions,
        "verdict": "planned",
    }


def truck_fill(values: Values) -> dict[str, object]:
    """Truck loads by both volume and weight, whichever binds first.

    Garments cube out before they weigh out on sea freight but the
    reverse happens with denim; the binding constraint is named.
    """
    cartons = positive_int(values, "cartons")
    carton_cbm = positive(values, "carton_cbm")
    carton_kg = positive(values, "carton_kg")
    truck_cbm = positive(values, "truck_cbm")
    truck_kg = positive(values, "truck_kg")
    by_volume = ceil(Decimal(cartons) * carton_cbm / truck_cbm)
    by_weight = ceil(Decimal(cartons) * carton_kg / truck_kg)
    trucks = max(by_volume, by_weight)
    return {
        "trucks_by_volume": by_volume,
        "trucks_by_weight": by_weight,
        "trucks": trucks,
        "binding": "volume" if by_volume >= by_weight else "weight",
        "last_truck_fill_pct": pct(Decimal(cartons) * carton_cbm, truck_cbm * trucks),
        "verdict": "planned",
    }


def port_cutoff_slack(values: Values) -> dict[str, object]:
    """Slack between factory ready time and port cutoff with transit.

    Ready time plus road transit plus documentation buffer must land
    before cutoff; negative slack is a missed vessel, priced in days
    of rollover to the next sailing.
    """
    ready_in_hours = d(values, "ready_in_hours")
    transit_hours = positive(values, "transit_hours")
    buffer_hours = d(values, "buffer_hours")
    cutoff_in_hours = d(values, "cutoff_in_hours")
    sailing_interval_days = positive_int(values, "sailing_interval_days")
    if min(ready_in_hours, buffer_hours, cutoff_in_hours) < 0:
        raise unusable("out_of_range", "hours cannot be negative")
    arrival = ready_in_hours + transit_hours + buffer_hours
    slack = cutoff_in_hours - arrival
    return {
        "arrival_in_hours": v.quantize(arrival, "0.01"),
        "slack_hours": v.quantize(slack, "0.01"),
        "rollover_days": 0 if slack >= 0 else sailing_interval_days,
        "verdict": "makes_vessel" if slack >= 0 else "misses_cutoff",
    }


def inventory_turns(values: Values) -> dict[str, object]:
    """Inventory turns and days of stock from average inventory value.

    Turns translate a stock ledger into time: days of stock is how
    long cash sits on shelves before it becomes a garment.
    """
    annual_cogs = Decimal(positive_int(values, "annual_cogs_cents"))
    average_inventory = Decimal(positive_int(values, "average_inventory_cents"))
    target_turns = positive(values, "target_turns")
    turns = annual_cogs / average_inventory
    target_inventory = annual_cogs / target_turns
    return {
        "turns": v.quantize(turns, "0.01"),
        "days_of_stock": v.quantize(Decimal(365) / turns, "0.01"),
        "target_inventory_cents": ceil(target_inventory),
        "excess_cents": ceil(max(average_inventory - target_inventory, Decimal(0))),
        "verdict": "lean" if turns >= target_turns else "overstocked",
    }


def pallet_pattern(values: Values) -> dict[str, object]:
    """Cartons per pallet layer by footprint, with overhang refused.

    Both orientations are tried and the better fit wins; a carton
    larger than the pallet in both orientations is refused rather
    than planned with overhang the carrier will reject.
    """
    pallet_l = positive(values, "pallet_length_cm")
    pallet_w = positive(values, "pallet_width_cm")
    carton_l = positive(values, "carton_length_cm")
    carton_w = positive(values, "carton_width_cm")
    layers = positive_int(values, "layers")
    straight = floor(pallet_l / carton_l) * floor(pallet_w / carton_w)
    rotated = floor(pallet_l / carton_w) * floor(pallet_w / carton_l)
    per_layer = max(straight, rotated)
    if per_layer == 0:
        raise unusable("carton_exceeds_pallet", "carton does not fit the pallet")
    utilisation = Decimal(per_layer) * carton_l * carton_w / (pallet_l * pallet_w) * 100
    return {
        "cartons_per_layer": per_layer,
        "orientation": "straight" if straight >= rotated else "rotated",
        "cartons_per_pallet": per_layer * layers,
        "footprint_utilisation_pct": v.quantize(utilisation, "0.01"),
        "verdict": "planned",
    }


def rollover_cost(values: Values) -> dict[str, object]:
    """Cost of missing a vessel: storage, rebooking and late penalty.

    Rollover is priced per day until the next sailing plus the
    contractual penalty the delay triggers, which is the number that
    justifies air-freighting part of the order instead.
    """
    cartons = positive_int(values, "cartons")
    storage_per_day = Decimal(positive_int(values, "storage_cents_per_carton_day"))
    days = positive_int(values, "days_to_next_sailing")
    rebooking = Decimal(i(values, "rebooking_cents"))
    order_value = Decimal(positive_int(values, "order_value_cents"))
    penalty_bp = bp_frac(values, "penalty_bp")
    if rebooking < 0:
        raise unusable("out_of_range", "rebooking cannot be negative")
    storage = Decimal(cartons) * storage_per_day * days
    penalty = order_value * penalty_bp
    return {
        "storage_cents": ceil(storage),
        "penalty_cents": ceil(penalty),
        "total_rollover_cents": ceil(storage + rebooking + penalty),
        "verdict": "costed",
    }


def shipment_window(values: Values) -> dict[str, object]:
    """Earliest and latest ship dates inside a buyer delivery window.

    Transit variability eats the window from both ends: ship too
    early and goods wait at destination, too late and the window
    closes before arrival.
    """
    window_start = i(values, "window_start_day")
    window_end = i(values, "window_end_day")
    transit_min = positive_int(values, "transit_min_days")
    transit_max = positive_int(values, "transit_max_days")
    if window_end < window_start or transit_max < transit_min:
        raise unusable("out_of_range", "window and transit ranges must be ordered")
    earliest_ship = window_start - transit_min
    latest_ship = window_end - transit_max
    return {
        "earliest_ship_day": earliest_ship,
        "latest_ship_day": latest_ship,
        "ship_window_days": latest_ship - earliest_ship,
        "verdict": "feasible" if latest_ship >= earliest_ship else "infeasible",
    }


def material_lead_risk(values: Values) -> dict[str, object]:
    """Probability-weighted delay from material lead-time variability.

    Expected delay is late probability times late days; the buffer
    that covers it is stated against the TNA slack actually held.
    """
    late_bp = bp_frac(values, "late_probability_bp")
    late_days = positive(values, "late_days")
    slack_days = d(values, "slack_days")
    if slack_days < 0:
        raise unusable("out_of_range", "slack cannot be negative")
    expected = late_bp * late_days
    return {
        "expected_delay_days": v.quantize(expected, "0.01"),
        "slack_days": v.quantize(slack_days, "0.01"),
        "buffer_shortfall_days": v.quantize(max(expected - slack_days, Decimal(0)), "0.01"),
        "verdict": "covered" if slack_days >= expected else "exposed",
    }


FREIGHT_CALCS: tuple[Calc, ...] = (
    C(
        "demurrage-cost",
        "days_at_terminal:int free_days:int=7 "
        "base_rate_cents:money tier_after_days:int=7 tier_rate_cents:money",
        demurrage_cost,
    ),
    C(
        "transit-buffer",
        "transit_days:int customs_days:int=3 buffer_days:int=2 days_until_instore:int",
        transit_buffer,
    ),
    C(
        "fcl-lcl-break-even",
        "volume_cbm container_cbm:decimal=67.7 "
        "container_rate_cents:money lcl_rate_cents_per_cbm:money",
        container_fill,
    ),
    C(
        "cutoff-readiness",
        "quantity:int packed:int days_to_cutoff:int demonstrated_daily_packing",
        cutoff_readiness,
    ),
    C("label-roll-usage", "labels:int labels_per_roll:int waste_bp:bp=200", label_roll_usage),
    C("serial-capacity", "start_serial:int end_serial:int daily_labels:int", serial_capacity),
    C("print-waste", "printed:int misprints:int cost_cents_per_label:int", print_waste),
    C(
        "hangtag-cost",
        "quantity:int ticket_cents:int sticker_cents:int pin_cents:int "
        "labour_cents_per_garment:int",
        hangtag_cost,
    ),
    C(
        "warehouse-space",
        "cartons:int cartons_per_pallet:int stack_levels:int aisle_bp:bp=3000",
        warehouse_space,
    ),
    C("truck-fill", "cartons:int carton_cbm carton_kg truck_cbm truck_kg", truck_fill),
    C(
        "port-cutoff-slack",
        "ready_in_hours transit_hours buffer_hours cutoff_in_hours sailing_interval_days:int=7",
        port_cutoff_slack,
    ),
    C(
        "inventory-turns",
        "annual_cogs_cents:int average_inventory_cents:int target_turns",
        inventory_turns,
    ),
    C(
        "pallet-pattern",
        "pallet_length_cm pallet_width_cm carton_length_cm carton_width_cm layers:int",
        pallet_pattern,
    ),
    C(
        "rollover-cost",
        "cartons:int storage_cents_per_carton_day:int days_to_next_sailing:int "
        "rebooking_cents:int=0 order_value_cents:int penalty_bp:bp=0",
        rollover_cost,
    ),
    C(
        "shipment-window",
        "window_start_day:int window_end_day:int transit_min_days:int transit_max_days:int",
        shipment_window,
    ),
    C("material-lead-risk", "late_probability_bp:bp late_days slack_days", material_lead_risk),
)
