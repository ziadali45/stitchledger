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
    wash_recipe_garments = positive_int(values, "garments")
    masses_kg = [dose * liquor / 1000 for dose in doses]
    costs = [masses_kg[slot] * prices[slot] for slot in range(chemicals)]
    total_cost = sum(costs, Decimal(0))
    dearest = max(range(chemicals), key=lambda slot: costs[slot])
    return {
        "chemicals": chemicals,
        "total_chemical_kg": v.quantize(sum(masses_kg, Decimal(0)), "0.0001"),
        "total_cost_cents": ceil(total_cost),
        "cost_per_garment_cents": v.quantize(total_cost / wash_recipe_garments, "0.0001"),
        "liquor_per_garment_litres": v.quantize(liquor / wash_recipe_garments, "0.0001"),
        "dearest_chemical_index": dearest,
        "dearest_cost_share_pct": pct(costs[dearest], total_cost) if total_cost else None,
        "verdict": "recipe_costed",
    }


@C(
    "stitches_per_garment:i heads:i rpm garments:i efficiency_bp:bp "
    "thread_m_per_1000_stitches thread_price_cents_per_km machine_rate_cents_per_hour:i"
)
def embroidery_stitch_costing(values: Values) -> dict[str, object]:
    """Embroidery time and thread cost from stitch count and head count.

    Multi-head machines sew a batch per cycle, so garment count
    rounds up to whole batches; the last part-filled batch still
    occupies the machine. Thread use scales with total stitches,
    while machine cost scales with batch time at stated efficiency.
    """
    stitches = positive_int(values, "stitches_per_garment")
    heads = positive_int(values, "heads")
    rpm = positive(values, "rpm")
    embroidery_stitch_garments = positive_int(values, "garments")
    efficiency = bp_frac(values, "efficiency_bp")
    if efficiency <= 0:
        raise unusable("out_of_range", "efficiency_bp must be positive")
    batches = ceil(Decimal(embroidery_stitch_garments) / heads)
    minutes_per_batch = Decimal(stitches) / (rpm * efficiency)
    machine_hours = Decimal(batches) * minutes_per_batch / 60
    thread_metres = (
        Decimal(stitches * embroidery_stitch_garments)
        * d(values, "thread_m_per_1000_stitches")
        / 1000
    )
    thread_cost = thread_metres / 1000 * d(values, "thread_price_cents_per_km")
    machine_cost = machine_hours * positive_int(values, "machine_rate_cents_per_hour")
    total_cost = thread_cost + machine_cost
    return {
        "batches": batches,
        "minutes_per_batch": v.quantize(minutes_per_batch),
        "machine_hours": v.quantize(machine_hours, "0.0001"),
        "thread_metres": v.quantize(thread_metres),
        "thread_cost_cents": ceil(thread_cost),
        "machine_cost_cents": ceil(machine_cost),
        "total_cost_cents": ceil(total_cost),
        "cost_per_garment_cents": v.quantize(total_cost / embroidery_stitch_garments, "0.0001"),
        "verdict": "embroidery_costed",
    }


@C("initial_conc_g_per_litre final_conc_g_per_litre liquor_litres fabric_kg salt_g_per_litre=0")
def dye_bath_exhaustion(values: Values) -> dict[str, object]:
    """Dye exhaustion, uptake and residual dye left in the bath.

    Exhaustion compares bath concentration before and after dyeing;
    uptake restates the same dye mass per kilogram of fabric, and
    residual dye is the effluent load the treatment plant inherits.
    Salt is priced in mass because it leaves with the bath too.
    """
    initial = positive(values, "initial_conc_g_per_litre")
    final = d(values, "final_conc_g_per_litre")
    if final > initial:
        raise unusable("out_of_range", "final concentration cannot exceed initial")
    liquor = positive(values, "liquor_litres")
    fabric = positive(values, "fabric_kg")
    exhausted_g = (initial - final) * liquor
    exhaustion = (initial - final) / initial
    return {
        "exhaustion_pct": pct(initial - final, initial),
        "dye_uptake_g_per_kg": v.quantize(exhausted_g / fabric, "0.0001"),
        "residual_dye_kg": v.quantize(final * liquor / 1000, "0.0001"),
        "liquor_ratio_litres_per_kg": v.quantize(liquor / fabric, "0.0001"),
        "salt_kg": v.quantize(d(values, "salt_g_per_litre") * liquor / 1000, "0.0001"),
        "verdict": "exhaustion_good" if exhaustion >= Decimal("0.8") else "exhaustion_poor",
    }


@C("target_gsm actual_gsm area_m2 price_cents_per_kg:i garments:i")
def fabric_gsm_variance_cost(values: Values) -> dict[str, object]:
    """Cost of fabric delivered heavier or lighter than specified GSM.

    Fabric bought by weight but consumed by area: every gram per
    square metre above target is paid for and sewn into garments
    that were costed lighter. Variance is signed, so underweight
    fabric reports a saving beside its quality risk.
    """
    target = positive(values, "target_gsm")
    actual = positive(values, "actual_gsm")
    area = positive(values, "area_m2")
    price = Decimal(positive_int(values, "price_cents_per_kg"))
    fabric_gsm_garments = positive_int(values, "garments")
    target_kg = target * area / 1000
    actual_kg = actual * area / 1000
    variance_kg = actual_kg - target_kg
    variance_cost = variance_kg * price
    variance_pct = (actual - target) * 100 / target
    return {
        "target_kg": v.quantize(target_kg, "0.0001"),
        "actual_kg": v.quantize(actual_kg, "0.0001"),
        "variance_kg": v.quantize(variance_kg, "0.0001"),
        "variance_pct": v.quantize(variance_pct),
        "variance_cost_cents": ceil(variance_cost),
        "cost_per_garment_cents": v.quantize(variance_cost / fabric_gsm_garments, "0.0001"),
        "verdict": "gsm_heavy"
        if variance_pct > 3
        else "gsm_light"
        if variance_pct < -3
        else "gsm_within_tolerance",
    }


@C("required_area_m2 roll_width_m roll_length_m shrinkage_bp:bp=0 defect_bp:bp=0 pieces:i")
def interlining_fusing_yield(values: Values) -> dict[str, object]:
    """Interlining rolls to buy after shrinkage and defect allowances.

    Fusing shrinkage and inspection defects consume area before a
    single collar is cut, so the net pattern area grosses up by
    both allowances before rounding to whole rolls. Surplus area
    is stated against the grossed requirement, not the net.
    """
    required = positive(values, "required_area_m2")
    roll_area = positive(values, "roll_width_m") * positive(values, "roll_length_m")
    shrinkage = bp_frac(values, "shrinkage_bp")
    defect = bp_frac(values, "defect_bp")
    if shrinkage >= 1 or defect >= 1:
        raise unusable("out_of_range", "shrinkage_bp and defect_bp must be below 10000")
    interlining_fusing_pieces = positive_int(values, "pieces")
    gross_required = required / ((1 - shrinkage) * (1 - defect))
    rolls = ceil(gross_required / roll_area)
    purchased = Decimal(rolls) * roll_area
    return {
        "net_area_m2": v.quantize(required, "0.0001"),
        "gross_required_m2": v.quantize(gross_required, "0.0001"),
        "roll_area_m2": v.quantize(roll_area, "0.0001"),
        "rolls": rolls,
        "purchased_area_m2": v.quantize(purchased, "0.0001"),
        "surplus_area_m2": v.quantize(purchased - gross_required, "0.0001"),
        "area_utilisation_pct": pct(gross_required, purchased),
        "net_area_per_piece_m2": v.quantize(required / interlining_fusing_pieces, "0.0001"),
        "verdict": "rolls_planned",
    }


MATERIAL_MODEL_CALCS: tuple[Calc, ...] = C.calcs
