"""Logistics planning arithmetic: critical path, cartons, containers and TNA buffers."""

from __future__ import annotations

import math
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


def critical_path(values: Values) -> dict[str, object]:
    """Longest chain through fabric, cutting, sewing and finishing days."""
    fabric = i(values, "fabric_days")
    trims = i(values, "trim_days")
    cutting = i(values, "cutting_days")
    sewing = i(values, "sewing_days")
    finishing = i(values, "finishing_days")
    buffer_days = i(values, "buffer_days")
    material = max(fabric, trims)
    total = material + cutting + sewing + finishing + buffer_days
    return {
        "material_days": material,
        "critical_material": "fabric" if fabric >= trims else "trims",
        "production_days": cutting + sewing + finishing,
        "total_lead_days": total,
        "buffer_pct": pct(Decimal(buffer_days), Decimal(total)) if total else Decimal(0),
    }


def carton_weight(values: Values) -> dict[str, object]:
    """Gross carton weight against a buyer limit, pieces to remove if over."""
    pieces = i(values, "pieces")
    garment_kg = positive(values, "garment_weight_kg")
    packaging_kg = d(values, "packaging_weight_kg")
    limit_kg = positive(values, "limit_kg")
    gross = garment_kg * pieces + packaging_kg
    excess = gross - limit_kg
    remove = math.ceil(excess / garment_kg) if excess > 0 else 0
    return {
        "gross_weight_kg": v.quantize(gross, "0.001"),
        "limit_kg": v.quantize(limit_kg, "0.001"),
        "excess_kg": v.quantize(max(excess, Decimal(0)), "0.001"),
        "pieces_to_remove": remove,
        "max_pieces": pieces - remove,
        "verdict": "pass" if excess <= 0 else "overweight",
    }


def ramp_up_output(values: Values) -> dict[str, object]:
    """Total output while a line ramps linearly to target daily rate.

    New styles do not start at full pitch: output climbs in equal
    daily steps from the first-day rate to target, so the ramp total
    is the trapezoid under that line and the shortfall against
    target-from-day-one is what the ship date must absorb.
    """
    start = i(values, "start_daily_pieces")
    target = i(values, "target_daily_pieces")
    days = i(values, "ramp_days")
    if days <= 0 or target <= 0:
        raise unusable("out_of_range", "ramp_days and target_daily_pieces must be positive")
    if start > target:
        raise unusable(
            "out_of_range",
            "start_daily_pieces cannot exceed target_daily_pieces",
            field="start_daily_pieces",
        )
    total = Decimal(days) * (Decimal(start) + Decimal(target)) / 2
    full = Decimal(days * target)
    return {
        "ramp_total_pieces": v.quantize(total, "0.01"),
        "average_daily_pieces": v.quantize(total / days, "0.01"),
        "full_rate_total_pieces": int(full),
        "shortfall_pieces": v.quantize(full - total, "0.01"),
        "daily_step_pieces": v.quantize(Decimal(target - start) / Decimal(days - 1), "0.01")
        if days > 1
        else Decimal(0),
    }


def bottleneck_relief(values: Values) -> dict[str, object]:
    """Output gained when the bottleneck cycle drops to the next station.

    Line output is set by the slowest station cycle; relieving it
    only helps until the second-slowest station binds, so the gain
    is capped at that next cycle rather than promised in full.
    """
    bottleneck = positive(values, "bottleneck_cycle_minutes")
    next_cycle = positive(values, "next_cycle_minutes")
    shift = positive(values, "shift_minutes")
    if next_cycle > bottleneck:
        raise unusable(
            "out_of_range",
            "next_cycle_minutes cannot exceed the bottleneck cycle",
            field="next_cycle_minutes",
        )
    current = shift / bottleneck
    relieved = shift / next_cycle
    return {
        "current_pieces_per_shift": v.quantize(current, "0.01"),
        "relieved_pieces_per_shift": v.quantize(relieved, "0.01"),
        "gain_pieces": v.quantize(relieved - current, "0.01"),
        "gain_pct": pct(relieved - current, current),
        "new_bottleneck_cycle_minutes": v.quantize(next_cycle, "0.0001"),
    }


def shipment_consolidation(values: Values) -> dict[str, object]:
    """Handling saving from consolidating orders into full containers.

    Shipping each order separately pays the per-shipment handling
    charge every time; pooling cartons into containers pays it per
    container. The saving is exact only if cartons truly pool, so
    container count rounds up on the pooled total.
    """
    orders = i(values, "orders")
    cartons_each = i(values, "cartons_per_order")
    per_container = i(values, "cartons_per_container")
    handling = Decimal(i(values, "handling_cents_per_shipment"))
    if orders <= 0 or cartons_each <= 0 or per_container <= 0:
        raise unusable(
            "out_of_range", "orders, cartons_per_order and cartons_per_container must be positive"
        )
    total_cartons = orders * cartons_each
    containers = -(-total_cartons // per_container)
    separate_cost = Decimal(orders) * handling
    consolidated_cost = Decimal(containers) * handling
    return {
        "total_cartons": total_cartons,
        "separate_shipments": orders,
        "consolidated_containers": containers,
        "separate_handling_cents": int(separate_cost),
        "consolidated_handling_cents": int(consolidated_cost),
        "saving_cents": int(separate_cost - consolidated_cost),
        "last_container_fill_pct": pct(
            Decimal(total_cartons - (containers - 1) * per_container), Decimal(per_container)
        ),
    }


def container_cartons(values: Values) -> dict[str, object]:
    """Whole cartons that fit a container at a usable-volume share."""
    carton = positive(values, "carton_cbm")
    container = positive(values, "container_cbm")
    utilisation = bp_frac(values, "utilisation_bp")
    if not 0 < utilisation <= 1:
        raise unusable(
            "out_of_range", "utilisation_bp must be within 1..10000", field="utilisation_bp"
        )
    usable = container * utilisation
    cartons = floor(usable / carton)
    used = Decimal(cartons) * carton
    return {
        "usable_cbm": v.quantize(usable, "0.0001"),
        "cartons_fit": cartons,
        "used_cbm": v.quantize(used, "0.0001"),
        "fill_pct": pct(used, container),
        "verdict": "fits" if cartons else "carton_too_large",
    }


def tna_buffer(values: Values) -> dict[str, object]:
    """Buffered TNA duration against the days actually available."""
    remaining = Decimal(positive_int(values, "remaining_task_days"))
    available = Decimal(i(values, "available_days"))
    buffer_bp = bp_frac(values, "buffer_bp")
    if available < 0 or buffer_bp < 0:
        raise unusable("out_of_range", "available days and buffer cannot be negative")
    buffered = remaining * (1 + buffer_bp)
    slack = available - buffered
    return {
        "buffered_days": v.quantize(buffered),
        "slack_days": v.quantize(slack),
        "buffer_days": v.quantize(buffered - remaining),
        "verdict": "on_track" if slack >= 0 else "late",
    }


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


LOGISTICS_CALCS: tuple[Calc, ...] = (
    C(
        "critical-path",
        "fabric_days:int trim_days:int cutting_days:int "
        "sewing_days:int finishing_days:int buffer_days:int=0",
        critical_path,
    ),
    C("carton-weight", "pieces:int garment_weight_kg packaging_weight_kg limit_kg", carton_weight),
    C(
        "ramp-up-output",
        "start_daily_pieces:int target_daily_pieces:int ramp_days:int",
        ramp_up_output,
    ),
    C(
        "bottleneck-relief",
        "bottleneck_cycle_minutes next_cycle_minutes shift_minutes:decimal=480",
        bottleneck_relief,
    ),
    C(
        "shipment-consolidation",
        "orders:int cartons_per_order:int "
        "cartons_per_container:int handling_cents_per_shipment:money",
        shipment_consolidation,
    ),
    C(
        "container-cartons",
        "carton_cbm container_cbm:decimal=67.7 utilisation_bp:bp=8500",
        container_cartons,
    ),
    C("tna-buffer", "remaining_task_days:int available_days:int buffer_bp:bp=1000", tna_buffer),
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
)
