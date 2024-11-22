"""Material arithmetic: roll splicing, shade lots, packs and wash recipes.

Fabric and trim are bought in rolls, lots and packs while orders
consume metres and pieces; the mismatch is where material money
leaks. These calculators price the mismatch explicitly instead of
burying it in a waste percentage nobody can audit.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    ceil,
    d,
    decimal_list,
    grouped,
    paired_lengths,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("production")


@C("roll_lengths_m:t lay_length_m splice_loss_m=0.3")
def roll_splice_plan(values: Values) -> dict[str, object]:
    """Rolls consumed in stated order to build one lay, splice loss charged.

    Rolls are spliced in the order listed because shade sequence is
    fixed on the table; each join consumes the stated splice loss.
    The remnant after the lay is named so it can be booked back to
    stock instead of disappearing into cutting waste.
    """
    roll_lengths = decimal_list(values, "roll_lengths_m")
    if any(length <= 0 for length in roll_lengths):
        raise unusable("out_of_range", "roll_lengths_m entries must be positive")
    lay_length = positive(values, "lay_length_m")
    splice_loss = d(values, "splice_loss_m")
    usable = Decimal(0)
    rolls_used = 0
    for length in roll_lengths:
        if rolls_used:
            usable -= splice_loss
        usable += length
        rolls_used += 1
        if usable >= lay_length:
            break
    splices = max(rolls_used - 1, 0)
    sufficient = usable >= lay_length
    return {
        "rolls_available": len(roll_lengths),
        "rolls_used": rolls_used,
        "splices": splices,
        "usable_m": v.quantize(usable, "0.001"),
        "lay_length_m": v.quantize(lay_length, "0.001"),
        "remnant_m": v.quantize(max(usable - lay_length, Decimal(0)), "0.001"),
        "shortfall_m": v.quantize(max(lay_length - usable, Decimal(0)), "0.001"),
        "lay_utilisation_pct": pct(lay_length, usable) if sufficient else None,
        "verdict": "lay_covered" if sufficient else "fabric_short",
    }


@C("lot_metres:t required_m")
def shade_lot_allocation(values: Values) -> dict[str, object]:
    """Fewest shade lots that cover a requirement, largest lots first.

    Every additional shade lot in one order risks a visible shade
    break between sizes, so allocation prefers large lots even when
    a combination of small lots would leave less surplus. Surplus
    metres are stated because they return to stock as a part lot.
    """
    lot_metres = decimal_list(values, "lot_metres")
    if any(metres <= 0 for metres in lot_metres):
        raise unusable("out_of_range", "lot_metres entries must be positive")
    required = positive(values, "required_m")
    ordered_lots = sorted(lot_metres, reverse=True)
    allocated = Decimal(0)
    lots_used = 0
    smallest_used: Decimal | None = None
    for metres in ordered_lots:
        allocated += metres
        lots_used += 1
        smallest_used = metres
        if allocated >= required:
            break
    sufficient = allocated >= required
    return {
        "lots_available": len(lot_metres),
        "total_available_m": v.quantize(sum(lot_metres, Decimal(0)), "0.001"),
        "lots_used": lots_used,
        "allocated_m": v.quantize(allocated, "0.001"),
        "surplus_m": v.quantize(max(allocated - required, Decimal(0)), "0.001"),
        "shortfall_m": v.quantize(max(required - allocated, Decimal(0)), "0.001"),
        "smallest_lot_used_m": v.quantize(smallest_used, "0.001") if smallest_used else None,
        "verdict": "lots_cover" if sufficient else "lots_short",
    }


@C("required_units:i pack_size:i pack_price_cents:i waste_bp:bp=0")
def trim_pack_rounding(values: Values) -> dict[str, object]:
    """Trim packs to buy once waste allowance and pack rounding apply.

    Buttons and labels arrive in fixed packs; the waste allowance
    inflates the requirement first, then rounding to whole packs
    adds a second surplus. Both surpluses are priced so a buyer can
    see what pack-size negotiation is worth.
    """
    required = positive_int(values, "required_units")
    pack_size = positive_int(values, "pack_size")
    pack_price = positive_int(values, "pack_price_cents")
    waste = bp_frac(values, "waste_bp")
    adjusted = Decimal(required) * (1 + waste)
    packs = ceil(adjusted / pack_size)
    purchased = packs * pack_size
    total_cost = packs * pack_price
    return {
        "required_units": required,
        "waste_allowance_units": ceil(adjusted) - required,
        "adjusted_units": ceil(adjusted),
        "packs": packs,
        "purchased_units": purchased,
        "surplus_units": purchased - required,
        "total_cost_cents": total_cost,
        "effective_cost_per_required_cents": v.quantize(Decimal(total_cost) / required, "0.0001"),
        "verdict": "pack_surplus_high" if purchased > required * Decimal("1.1") else "pack_tight",
    }


@C("doses_g_per_litre:t prices_cents_per_kg:t liquor_litres garments:i")
def wash_recipe_costing(values: Values) -> dict[str, object]:
    """Chemical cost of a wash recipe from dose, liquor and garment count.

    Doses are grams per litre of liquor, so chemical mass follows
    bath volume rather than garment count directly; dividing by
    garments gives the per-piece chemical cost a wash price must
    recover, and the dearest chemical's share names the negotiation.
    """
    doses = decimal_list(values, "doses_g_per_litre")
    prices = decimal_list(values, "prices_cents_per_kg")
    chemicals = paired_lengths(doses, prices, "doses_g_per_litre/prices_cents_per_kg")
    liquor = positive(values, "liquor_litres")
    garments = positive_int(values, "garments")
    masses_kg = [dose * liquor / 1000 for dose in doses]
    costs = [masses_kg[slot] * prices[slot] for slot in range(chemicals)]
    total_cost = sum(costs, Decimal(0))
    dearest = max(range(chemicals), key=lambda slot: costs[slot])
    return {
        "chemicals": chemicals,
        "total_chemical_kg": v.quantize(sum(masses_kg, Decimal(0)), "0.0001"),
        "total_cost_cents": ceil(total_cost),
        "cost_per_garment_cents": v.quantize(total_cost / garments, "0.0001"),
        "liquor_per_garment_litres": v.quantize(liquor / garments, "0.0001"),
        "dearest_chemical_index": dearest,
        "dearest_cost_share_pct": pct(costs[dearest], total_cost) if total_cost else None,
        "verdict": "recipe_costed",
    }


MATERIAL_MODEL_CALCS: tuple[Calc, ...] = C.calcs
