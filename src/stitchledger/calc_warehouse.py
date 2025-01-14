"""Labels, serials and warehouse space arithmetic."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, floor, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("planning")


@C("labels:i labels_per_roll:i waste_bp:bp=200")
def label_roll_usage(values: Values) -> dict[str, object]:
    """Label rolls needed for a print run including setup waste.

    Setup and calibration labels are consumed per roll change, so the
    roll count depends on usable labels per roll after waste, not the
    nominal roll size printed on the box.
    """
    labels = values.positive_int("labels")
    per_roll = values.positive_int("labels_per_roll")
    waste_bp = values.bp_frac("waste_bp")
    if not 0 <= waste_bp < 1:
        raise unusable("out_of_range", "waste_bp must be within 0..9999", field="waste_bp")
    usable = floor(Decimal(per_roll) * (1 - waste_bp))
    if usable <= 0:
        raise unusable("out_of_range", "waste leaves no usable labels per roll")
    rolls = ceil(Decimal(labels) / Decimal(usable))
    return verdict_payload(
        "planned",
        usable_per_roll=usable,
        rolls=rolls,
        labels_printed=rolls * per_roll,
        waste_labels=rolls * per_roll - labels,
    )


@C("start_serial:i end_serial:i daily_labels:i")
def serial_capacity(values: Values) -> dict[str, object]:
    """How long a serial range lasts at a stated daily label volume.

    Prefixes are finite: at a known daily carton volume the exhaustion
    date decides when a new prefix must be registered with the buyer.
    """
    start = values.positive_int("start_serial")
    end = values.positive_int("end_serial")
    daily = values.positive_int("daily_labels")
    if end < start:
        raise unusable("out_of_range", "end_serial cannot precede start_serial")
    serial_capacity_value = end - start + 1
    return verdict_payload(
        "ample" if serial_capacity_value >= daily * 30 else "register_new_prefix",
        capacity=serial_capacity_value,
        days_of_supply=serial_capacity_value // daily,
        remainder_labels=serial_capacity_value % daily,
    )


@C("printed:i misprints:i cost_cents_per_label:i")
def print_waste(values: Values) -> dict[str, object]:
    """Misprint and reprint waste against the label budget.

    Reprints are not free serials: each reprinted carton label must
    void the original, so waste is reported as voided serials as well
    as cost.
    """
    printed = values.positive_int("printed")
    misprints = values.integer("misprints")
    cost_each = Decimal(values.integer("cost_cents_per_label"))
    if misprints < 0 or misprints > printed or cost_each < 0:
        raise unusable("out_of_range", "misprints within printed; cost cannot be negative")
    return verdict_payload(
        "within_budget" if misprints * 50 <= printed else "excess_waste",
        good_labels=printed - misprints,
        waste_pct=pct(Decimal(misprints), Decimal(printed)),
        voided_serials=misprints,
        waste_cents=ceil(Decimal(misprints) * cost_each),
    )


@C("quantity:i ticket_cents:i sticker_cents:i pin_cents:i labour_cents_per_garment:i")
def hangtag_cost(values: Values) -> dict[str, object]:
    """Hangtag and ticket cost per garment across tag components.

    Buyer tickets, price stickers and string pins price separately;
    the per-garment total is what belongs in the costing sheet.
    """
    hangtag_cost_quantity = values.positive_int("quantity")
    ticket = Decimal(values.integer("ticket_cents"))
    sticker = Decimal(values.integer("sticker_cents"))
    pin = Decimal(values.integer("pin_cents"))
    labour = Decimal(values.integer("labour_cents_per_garment"))
    if min(ticket, sticker, pin, labour) < 0:
        raise unusable("out_of_range", "component costs cannot be negative")
    per_garment = ticket + sticker + pin + labour
    return verdict_payload(
        "priced",
        per_garment_cents=ceil(per_garment),
        total_cents=ceil(per_garment * hangtag_cost_quantity),
        total_usd=v.format_money(ceil(per_garment * hangtag_cost_quantity)),
    )


@C("cartons:i cartons_per_pallet:i stack_levels:i aisle_bp:bp=3000")
def warehouse_space(values: Values) -> dict[str, object]:
    """Warehouse pallet positions for carton stock at a stacking height.

    Floor positions, not cubic metres, are what a warehouse rents;
    stacking height and aisle share turn carton volume into rent.
    """
    cartons = values.positive_int("cartons")
    per_pallet = values.positive_int("cartons_per_pallet")
    stack_levels = values.positive_int("stack_levels")
    aisle_bp = values.bp_frac("aisle_bp")
    if not 0 <= aisle_bp < 1:
        raise unusable("out_of_range", "aisle_bp must be within 0..9999")
    pallets = ceil(Decimal(cartons) / per_pallet)
    positions = ceil(Decimal(pallets) / stack_levels)
    gross_positions = ceil(Decimal(positions) / (1 - aisle_bp))
    return verdict_payload(
        "planned",
        pallets=pallets,
        floor_positions=positions,
        gross_positions_with_aisles=gross_positions,
    )


@C("annual_cogs_cents:i average_inventory_cents:i target_turns")
def inventory_turns(values: Values) -> dict[str, object]:
    """Inventory turns and days of stock from average inventory value.

    Turns translate a stock ledger into time: days of stock is how
    long cash sits on shelves before it becomes a garment.
    """
    annual_cogs = Decimal(values.positive_int("annual_cogs_cents"))
    average_inventory = Decimal(values.positive_int("average_inventory_cents"))
    target_turns = values.positive("target_turns")
    turns = annual_cogs / average_inventory
    target_inventory = annual_cogs / target_turns
    return verdict_payload(
        "lean" if turns >= target_turns else "overstocked",
        turns=v.quantize(turns, "0.01"),
        days_of_stock=v.quantize(Decimal(365) / turns, "0.01"),
        target_inventory_cents=ceil(target_inventory),
        excess_cents=ceil(max(average_inventory - target_inventory, Decimal(0))),
    )


@C("pallet_length_cm pallet_width_cm carton_length_cm carton_width_cm layers:i")
def pallet_pattern(values: Values) -> dict[str, object]:
    """Cartons per pallet layer by footprint, with overhang refused.

    Both orientations are tried and the better fit wins; a carton
    larger than the pallet in both orientations is refused rather
    than planned with overhang the carrier will reject.
    """
    pallet_l = values.positive("pallet_length_cm")
    pallet_w = values.positive("pallet_width_cm")
    carton_l = values.positive("carton_length_cm")
    carton_w = values.positive("carton_width_cm")
    layers = values.positive_int("layers")
    straight = floor(pallet_l / carton_l) * floor(pallet_w / carton_w)
    rotated = floor(pallet_l / carton_w) * floor(pallet_w / carton_l)
    per_layer = max(straight, rotated)
    if per_layer == 0:
        raise unusable("carton_exceeds_pallet", "carton does not fit the pallet")
    utilisation = Decimal(per_layer) * carton_l * carton_w / (pallet_l * pallet_w) * 100
    return verdict_payload(
        "planned",
        cartons_per_layer=per_layer,
        orientation="straight" if straight >= rotated else "rotated",
        cartons_per_pallet=per_layer * layers,
        footprint_utilisation_pct=v.quantize(utilisation, "0.01"),
    )


WAREHOUSE_CALCS: tuple[Calc, ...] = C.calcs
