"""Material arithmetic: roll splicing, shade lots, packs and wash recipes.

Fabric and trim are bought in rolls, lots and packs while orders
consume metres and pieces; the mismatch is where material money
leaks. These calculators price the mismatch explicitly instead of
burying it in a waste percentage nobody can audit.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped, paired_lengths, pct
from stitchledger.errors import out_of_range

C = grouped("production")


@C("roll_lengths_m:t lay_length_m splice_loss_m=0.3")
def roll_splice_plan(values: Values) -> CalcResult:
    """Rolls consumed in stated order to build one lay, splice loss charged.

    Rolls are spliced in the order listed because shade sequence is
    fixed on the table; each join consumes the stated splice loss.
    The remnant after the lay is named so it can be booked back to
    stock instead of disappearing into cutting waste.
    """
    roll_lengths = values.decimal_list("roll_lengths_m")
    if any(length <= 0 for length in roll_lengths):
        raise out_of_range("roll_lengths_m entries must be positive")
    lay_length = values.positive("lay_length_m")
    splice_loss = values.decimal("splice_loss_m")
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
    return "lay_covered" if sufficient else "fabric_short", {
        "rolls_available": len(roll_lengths),
        "rolls_used": rolls_used,
        "splices": splices,
        "usable_m": v.quantize(usable, "0.001"),
        "lay_length_m": v.quantize(lay_length, "0.001"),
        "remnant_m": v.quantize(max(usable - lay_length, Decimal(0)), "0.001"),
        "shortfall_m": v.quantize(max(lay_length - usable, Decimal(0)), "0.001"),
        "lay_utilisation_pct": pct(lay_length, usable) if sufficient else None,
    }


@C("lot_metres:t required_m")
def shade_lot_allocation(values: Values) -> CalcResult:
    """Fewest shade lots that cover a requirement, largest lots first.

    Every additional shade lot in one order risks a visible shade
    break between sizes, so allocation prefers large lots even when
    a combination of small lots would leave less surplus. Surplus
    metres are stated because they return to stock as a part lot.
    """
    lot_metres = values.decimal_list("lot_metres")
    if any(metres <= 0 for metres in lot_metres):
        raise out_of_range("lot_metres entries must be positive")
    required = values.positive("required_m")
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
    return "lots_cover" if sufficient else "lots_short", {
        "lots_available": len(lot_metres),
        "total_available_m": v.quantize(sum(lot_metres, Decimal(0)), "0.001"),
        "lots_used": lots_used,
        "allocated_m": v.quantize(allocated, "0.001"),
        "surplus_m": v.quantize(max(allocated - required, Decimal(0)), "0.001"),
        "shortfall_m": v.quantize(max(required - allocated, Decimal(0)), "0.001"),
        "smallest_lot_used_m": v.quantize(smallest_used, "0.001") if smallest_used else None,
    }


@C("required_units:i pack_size:i pack_price_cents:i waste_bp:bp=0")
def trim_pack_rounding(values: Values) -> CalcResult:
    """Trim packs to buy once waste allowance and pack rounding apply.

    Buttons and labels arrive in fixed packs; the waste allowance
    inflates the requirement first, then rounding to whole packs
    adds a second surplus. Both surpluses are priced so a buyer can
    see what pack-size negotiation is worth.
    """
    required = values.positive_int("required_units")
    pack_size = values.positive_int("pack_size")
    pack_price = values.positive_int("pack_price_cents")
    waste = values.bp_frac("waste_bp")
    adjusted = Decimal(required) * (1 + waste)
    packs = ceil(adjusted / pack_size)
    purchased = packs * pack_size
    total_cost = packs * pack_price
    return "pack_surplus_high" if purchased > required * Decimal("1.1") else "pack_tight", {
        "required_units": required,
        "waste_allowance_units": ceil(adjusted) - required,
        "adjusted_units": ceil(adjusted),
        "packs": packs,
        "purchased_units": purchased,
        "surplus_units": purchased - required,
        "total_cost_cents": total_cost,
        "effective_cost_per_required_cents": v.quantize(Decimal(total_cost) / required, "0.0001"),
    }


@C("doses_g_per_litre:t prices_cents_per_kg:t liquor_litres garments:i")
def wash_recipe_costing(values: Values) -> CalcResult:
    """Chemical cost of a wash recipe from dose, liquor and garment count.

    Doses are grams per litre of liquor, so chemical mass follows
    bath volume rather than garment count directly; dividing by
    garments gives the per-piece chemical cost a wash price must
    recover, and the dearest chemical's share names the negotiation.
    """
    doses = values.decimal_list("doses_g_per_litre")
    prices = values.decimal_list("prices_cents_per_kg")
    chemicals = paired_lengths(doses, prices, "doses_g_per_litre/prices_cents_per_kg")
    liquor = values.positive("liquor_litres")
    wash_recipe_garments = values.positive_int("garments")
    masses_kg = [dose * liquor / 1000 for dose in doses]
    costs = [masses_kg[slot] * prices[slot] for slot in range(chemicals)]
    total_cost = sum(costs, Decimal(0))
    dearest = max(range(chemicals), key=lambda slot: costs[slot])
    return "recipe_costed", {
        "chemicals": chemicals,
        "total_chemical_kg": v.quantize(sum(masses_kg, Decimal(0)), "0.0001"),
        "total_cost_cents": ceil(total_cost),
        "cost_per_garment_cents": v.quantize(total_cost / wash_recipe_garments, "0.0001"),
        "liquor_per_garment_litres": v.quantize(liquor / wash_recipe_garments, "0.0001"),
        "dearest_chemical_index": dearest,
        "dearest_cost_share_pct": pct(costs[dearest], total_cost) if total_cost else None,
    }


@C(
    "stitches_per_garment:i heads:i rpm garments:i efficiency_bp:bp "
    "thread_m_per_1000_stitches thread_price_cents_per_km machine_rate_cents_per_hour:i"
)
def embroidery_stitch_costing(values: Values) -> CalcResult:
    """Embroidery time and thread cost from stitch count and head count.

    Multi-head machines sew a batch per cycle, so garment count
    rounds up to whole batches; the last part-filled batch still
    occupies the machine. Thread use scales with total stitches,
    while machine cost scales with batch time at stated efficiency.
    """
    stitches = values.positive_int("stitches_per_garment")
    heads = values.positive_int("heads")
    rpm = values.positive("rpm")
    embroidery_stitch_garments = values.positive_int("garments")
    efficiency = values.bp_frac("efficiency_bp")
    if efficiency <= 0:
        raise out_of_range("efficiency_bp must be positive")
    batches = ceil(Decimal(embroidery_stitch_garments) / heads)
    minutes_per_batch = Decimal(stitches) / (rpm * efficiency)
    machine_hours = Decimal(batches) * minutes_per_batch / 60
    thread_metres = (
        Decimal(stitches * embroidery_stitch_garments)
        * values.decimal("thread_m_per_1000_stitches")
        / 1000
    )
    thread_cost = thread_metres / 1000 * values.decimal("thread_price_cents_per_km")
    machine_cost = machine_hours * values.positive_int("machine_rate_cents_per_hour")
    total_cost = thread_cost + machine_cost
    return "embroidery_costed", {
        "batches": batches,
        "minutes_per_batch": v.quantize(minutes_per_batch),
        "machine_hours": v.quantize(machine_hours, "0.0001"),
        "thread_metres": v.quantize(thread_metres),
        "thread_cost_cents": ceil(thread_cost),
        "machine_cost_cents": ceil(machine_cost),
        "total_cost_cents": ceil(total_cost),
        "cost_per_garment_cents": v.quantize(total_cost / embroidery_stitch_garments, "0.0001"),
    }


@C("initial_conc_g_per_litre final_conc_g_per_litre liquor_litres fabric_kg salt_g_per_litre=0")
def dye_bath_exhaustion(values: Values) -> CalcResult:
    """Dye exhaustion, uptake and residual dye left in the bath.

    Exhaustion compares bath concentration before and after dyeing;
    uptake restates the same dye mass per kilogram of fabric, and
    residual dye is the effluent load the treatment plant inherits.
    Salt is priced in mass because it leaves with the bath too.
    """
    initial = values.positive("initial_conc_g_per_litre")
    final = values.decimal("final_conc_g_per_litre")
    if final > initial:
        raise out_of_range("final concentration cannot exceed initial")
    liquor = values.positive("liquor_litres")
    fabric = values.positive("fabric_kg")
    exhausted_g = (initial - final) * liquor
    exhaustion = (initial - final) / initial
    return "exhaustion_good" if exhaustion >= Decimal("0.8") else "exhaustion_poor", {
        "exhaustion_pct": pct(initial - final, initial),
        "dye_uptake_g_per_kg": v.quantize(exhausted_g / fabric, "0.0001"),
        "residual_dye_kg": v.quantize(final * liquor / 1000, "0.0001"),
        "liquor_ratio_litres_per_kg": v.quantize(liquor / fabric, "0.0001"),
        "salt_kg": v.quantize(values.decimal("salt_g_per_litre") * liquor / 1000, "0.0001"),
    }


@C("target_gsm actual_gsm area_m2 price_cents_per_kg:i garments:i")
def fabric_gsm_variance_cost(values: Values) -> CalcResult:
    """Cost of fabric delivered heavier or lighter than specified GSM.

    Fabric bought by weight but consumed by area: every gram per
    square metre above target is paid for and sewn into garments
    that were costed lighter. Variance is signed, so underweight
    fabric reports a saving beside its quality risk.
    """
    target = values.positive("target_gsm")
    actual = values.positive("actual_gsm")
    area = values.positive("area_m2")
    price = Decimal(values.positive_int("price_cents_per_kg"))
    fabric_gsm_garments = values.positive_int("garments")
    target_kg = target * area / 1000
    actual_kg = actual * area / 1000
    variance_kg = actual_kg - target_kg
    variance_cost = variance_kg * price
    variance_pct = (actual - target) * 100 / target
    return (
        "gsm_heavy"
        if variance_pct > 3
        else "gsm_light"
        if variance_pct < -3
        else "gsm_within_tolerance"
    ), {
        "target_kg": v.quantize(target_kg, "0.0001"),
        "actual_kg": v.quantize(actual_kg, "0.0001"),
        "variance_kg": v.quantize(variance_kg, "0.0001"),
        "variance_pct": v.quantize(variance_pct),
        "variance_cost_cents": ceil(variance_cost),
        "cost_per_garment_cents": v.quantize(variance_cost / fabric_gsm_garments, "0.0001"),
    }


@C("required_area_m2 roll_width_m roll_length_m shrinkage_bp:bp=0 defect_bp:bp=0 pieces:i")
def interlining_fusing_yield(values: Values) -> CalcResult:
    """Interlining rolls to buy after shrinkage and defect allowances.

    Fusing shrinkage and inspection defects consume area before a
    single collar is cut, so the net pattern area grosses up by
    both allowances before rounding to whole rolls. Surplus area
    is stated against the grossed requirement, not the net.
    """
    required = values.positive("required_area_m2")
    roll_area = values.positive("roll_width_m") * values.positive("roll_length_m")
    shrinkage = values.bp_frac("shrinkage_bp")
    defect = values.bp_frac("defect_bp")
    if shrinkage >= 1 or defect >= 1:
        raise out_of_range("shrinkage_bp and defect_bp must be below 10000")
    interlining_fusing_pieces = values.positive_int("pieces")
    gross_required = required / ((1 - shrinkage) * (1 - defect))
    rolls = ceil(gross_required / roll_area)
    purchased = Decimal(rolls) * roll_area
    return "rolls_planned", {
        "net_area_m2": v.quantize(required, "0.0001"),
        "gross_required_m2": v.quantize(gross_required, "0.0001"),
        "roll_area_m2": v.quantize(roll_area, "0.0001"),
        "rolls": rolls,
        "purchased_area_m2": v.quantize(purchased, "0.0001"),
        "surplus_area_m2": v.quantize(purchased - gross_required, "0.0001"),
        "area_utilisation_pct": pct(gross_required, purchased),
        "net_area_per_piece_m2": v.quantize(required / interlining_fusing_pieces, "0.0001"),
    }


@C("stretched_length_cm recovered_length_cm original_length_cm")
def swim_elastic_recovery(values: Values) -> CalcResult:
    """Elastic growth and recovery after stretch, against the original length."""
    stretched = values.decimal("stretched_length_cm")
    recovered = values.decimal("recovered_length_cm")
    original = values.decimal("original_length_cm")
    growth = recovered - original

    return "elastic_recovered" if growth <= original * Decimal("0.02") else "elastic_grown", {
        "growth_cm": v.quantize(growth, "0.01"),
        "growth_pct": pct(growth, original),
        "recovery_pct": pct(stretched - recovered, stretched - original)
        if stretched > original
        else Decimal(0),
    }


@C("strength_before_n strength_after_n exposure_hours")
def swim_chlorine_resistance(values: Values) -> CalcResult:
    """Strength retained after chlorinated-water exposure, per hour of loss."""
    before = values.decimal("strength_before_n")
    after = values.decimal("strength_after_n")
    hours = values.decimal("exposure_hours")
    retained = pct(after, before)

    return "chlorine_resistant" if retained >= 80 else "chlorine_degraded", {
        "retained_pct": retained,
        "loss_per_hour_pct": v.quantize((Decimal(100) - retained) / hours, "0.0001"),
    }


@C("uv_transmittance_bp:bp transmittance_variance_bp:bp=0")
def swim_upf_rating(values: Values) -> CalcResult:
    """Ultraviolet protection factor from measured transmittance plus variance."""
    transmittance = values.integer("uv_transmittance_bp")
    variance = values.integer("transmittance_variance_bp")
    effective = transmittance + variance
    upf = Decimal(10000) / effective if effective else Decimal(999)

    return "upf_excellent" if upf >= 50 else "upf_limited", {
        "effective_transmittance_bp": effective,
        "upf": v.quantize(min(upf, Decimal(999)), "0.1"),
    }


@C("shell_area_m2 lining_share_bp:bp garments:i waste_bp:bp=0")
def swim_lining_consumption(values: Values) -> CalcResult:
    """Lining area per garment and order from shell area and lined share."""
    shell = values.decimal("shell_area_m2")
    share = values.integer("lining_share_bp")
    garments = values.positive_int("garments")
    waste = values.integer("waste_bp")
    net = shell * Decimal(share) / 10000
    gross = net * (1 + Decimal(waste) / 10000)

    return "lining_full" if share >= 9000 else "lining_partial", {
        "net_m2_per_garment": v.quantize(net, "0.0001"),
        "gross_m2_per_garment": v.quantize(gross, "0.0001"),
        "order_lining_m2": v.quantize(gross * garments, "0.1"),
    }


@C("base_cup_volume_ml grade_step_ml sizes:i")
def swim_cup_grading(values: Values) -> CalcResult:
    """Cup volume range across the graded size set from base and step."""
    base = values.decimal("base_cup_volume_ml")
    step = values.decimal("grade_step_ml")
    sizes = values.positive_int("sizes")
    largest = base + step * (sizes - 1)

    return "cup_range_wide" if largest >= base * 2 else "cup_range_standard", {
        "smallest_ml": v.quantize(base, "0.1"),
        "largest_ml": v.quantize(largest, "0.1"),
        "range_ml": v.quantize(largest - base, "0.1"),
    }


@C("body_mass_kg straps:i safety_factor")
def swim_strap_load(values: Values) -> CalcResult:
    """Load per strap and required strength at the stated safety factor."""
    mass = values.decimal("body_mass_kg")
    straps = values.positive_int("straps")
    factor = values.decimal("safety_factor")
    load_n = mass * Decimal("9.81") / straps

    return "strap_heavy_load" if load_n > 150 else "strap_standard", {
        "load_per_strap_n": v.quantize(load_n, "0.1"),
        "required_strength_n": v.quantize(load_n * factor, "0.1"),
    }


@C("panel_width_cm motif_width_cm repeats:i")
def swim_print_placement(values: Values) -> CalcResult:
    """Motif repeats against panel width: coverage, margin and fit."""
    panel = values.decimal("panel_width_cm")
    motif = values.decimal("motif_width_cm")
    repeats = values.positive_int("repeats")
    used = motif * repeats

    return "print_fits" if used <= panel else "print_overflows", {
        "used_width_cm": v.quantize(used, "0.1"),
        "margin_cm": v.quantize(panel - used, "0.1"),
        "coverage_pct": pct(used, panel),
    }


@C("colour_change_grade exposure_cycles:i required_grade")
def swim_saltwater_fade(values: Values) -> CalcResult:
    """Colour-change grade margin after saltwater exposure cycles."""
    grade = values.decimal("colour_change_grade")
    cycles = values.positive_int("exposure_cycles")
    required = values.decimal("required_grade")

    return "fade_held" if grade >= required else "fade_failed", {
        "grade_margin": v.quantize(grade - required, "0.01"),
        "cycles_tested": cycles,
    }


@C("fabric_gsm:i tog_rating")
def thermal_tog_per_weight(values: Values) -> CalcResult:
    """Insulation tog per fabric weight for base-layer comparison."""
    gsm = values.positive_int("fabric_gsm")
    tog = values.decimal("tog_rating")
    return "thermal_efficient" if tog * 100 >= gsm else "thermal_heavy", {
        "tog_per_100gsm": v.quantize(tog * 100 / gsm, "0.01")
    }


@C("merino_share_bp:bp required_bp:bp")
def thermal_merino_share(values: Values) -> CalcResult:
    """Merino share of the blend against the odour-control requirement."""
    share = values.integer("merino_share_bp")
    required = values.integer("required_bp")
    return "merino_held" if share >= required else "merino_low", {
        "margin_bp": share - required,
        "share_pct": v.quantize(Decimal(share) / 100, "0.01"),
    }


@C("wicking_height_cm minutes:i")
def thermal_wicking_rate(values: Values) -> CalcResult:
    """Capillary wicking height per minute in the strip test."""
    height = values.positive("wicking_height_cm")
    minutes = values.positive_int("minutes")
    rate = height / minutes
    return "wicking_fast" if rate >= Decimal("0.5") else "wicking_slow", {
        "cm_per_minute": v.quantize(rate, "0.001")
    }


@C("drying_minutes:i required_minutes:i")
def thermal_drying_time(values: Values) -> CalcResult:
    """Drying time after saturation against the requirement."""
    drying = values.positive_int("drying_minutes")
    required = values.positive_int("required_minutes")
    return "dries_fast" if drying <= required else "dries_slow", {
        "margin_minutes": required - drying
    }


@C("seam_count:i flatlock_share_bp:bp")
def thermal_seam_comfort(values: Values) -> CalcResult:
    """Flatlock share of seams against skin-contact comfort."""
    seams = values.positive_int("seam_count")
    share = values.integer("flatlock_share_bp")
    return "seams_flat" if share >= 8000 else "seams_raised", {
        "flatlock_seams": seams * share // 10000,
        "share_pct": v.quantize(Decimal(share) / 100, "0.01"),
    }


@C("cuff_length_cm wrist_cm")
def thermal_cuff_length(values: Values) -> CalcResult:
    """Thumbhole cuff length beyond the wrist measurement."""
    cuff = values.positive("cuff_length_cm")
    wrist = values.positive("wrist_cm")
    return "cuff_covers" if cuff >= wrist else "cuff_short", {
        "margin_cm": v.quantize(cuff - wrist, "0.1")
    }


@C("odour_grade:i required_grade:i wears:i")
def thermal_odour_retention(values: Values) -> CalcResult:
    """Odour grade after repeated wears against the requirement."""
    grade = values.nonnegative_int("odour_grade")
    required = values.positive_int("required_grade")
    wears = values.positive_int("wears")
    return "odour_held" if grade >= required else "odour_retained", {
        "margin": grade - required,
        "wears": wears,
    }


@C("layer_weight_g total_outfit_g")
def thermal_layer_share(values: Values) -> CalcResult:
    """Base layer share of total outfit weight."""
    layer = values.positive("layer_weight_g")
    total = values.positive("total_outfit_g")
    share = pct(layer, total)
    return "layer_light" if share <= 15 else "layer_heavy", {"share_pct": share}


@C("head_circumference_cm cap_circumference_cm")
def cap_size_fit(values: Values) -> CalcResult:
    """Cap circumference ease over head measurement."""
    head = values.positive("head_circumference_cm")
    cap = values.positive("cap_circumference_cm")
    ease = cap - head
    return "cap_fits" if Decimal(0) <= ease <= 2 else "cap_off_size", {
        "ease_cm": v.quantize(ease, "0.1")
    }


@C("brim_width_cm face_width_cm")
def hat_brim_shade(values: Values) -> CalcResult:
    """Hat brim width against face width for shade coverage."""
    brim = values.positive("brim_width_cm")
    face = values.positive("face_width_cm")
    return "brim_shades" if brim >= face / 2 else "brim_narrow", {
        "brim_ratio": v.quantize(brim / face, "0.001")
    }


@C("scarf_length_cm neck_circumference_cm wraps:i")
def scarf_wrap_length(values: Values) -> CalcResult:
    """Scarf tails remaining after the stated neck wraps."""
    scarf = values.positive("scarf_length_cm")
    neck = values.positive("neck_circumference_cm")
    wraps = values.positive_int("wraps")
    tail = (scarf - neck * wraps) / 2
    return "scarf_tails_long" if tail >= 20 else "scarf_tails_short", {
        "tail_cm": v.quantize(tail, "0.1")
    }


@C("belt_length_cm waist_cm hole_spacing_cm")
def belt_hole_position(values: Values) -> CalcResult:
    """Belt hole index for the waist measurement."""
    belt = values.positive("belt_length_cm")
    waist = values.positive("waist_cm")
    spacing = values.positive("hole_spacing_cm")
    overhang = belt - waist
    return "belt_fits" if overhang >= 10 else "belt_short", {
        "overhang_cm": v.quantize(overhang, "0.1"),
        "holes_beyond_waist": int(overhang / spacing),
    }


@C("bag_volume_litres load_kg")
def tote_load_density(values: Values) -> CalcResult:
    """Tote load density against comfortable carry."""
    volume = values.positive("bag_volume_litres")
    load = values.positive("load_kg")
    density = load / volume
    return "carry_heavy" if load > 8 else "carry_standard", {
        "kg_per_litre": v.quantize(density, "0.001")
    }


@C("strap_length_cm torso_cm")
def crossbody_strap_drop(values: Values) -> CalcResult:
    """Crossbody strap drop below the shoulder point."""
    strap = values.positive("strap_length_cm")
    torso = values.positive("torso_cm")
    drop = strap / 2
    return "drop_hip" if drop >= torso else "drop_waist", {"drop_cm": v.quantize(drop, "0.1")}


@C("glove_length_cm hand_length_cm")
def glove_length_fit(values: Values) -> CalcResult:
    """Glove length ease over hand length."""
    glove = values.positive("glove_length_cm")
    hand = values.positive("hand_length_cm")
    return "glove_fits" if glove >= hand else "glove_short", {
        "ease_cm": v.quantize(glove - hand, "0.1")
    }


@C("sock_cuff_cm ankle_cm")
def sock_cuff_grip(values: Values) -> CalcResult:
    """Sock cuff circumference against ankle for stay-up grip."""
    cuff = values.positive("sock_cuff_cm")
    ankle = values.positive("ankle_cm")
    return "sock_stays" if cuff <= ankle else "sock_slips", {
        "margin_cm": v.quantize(ankle - cuff, "0.1")
    }


@C("wader_height_cm water_depth_cm")
def fishing_wader_height(values: Values) -> CalcResult:
    """Wader height clearance above wading depth."""
    wader = values.positive("wader_height_cm")
    depth = values.positive("water_depth_cm")
    return "wader_dry" if wader > depth else "wader_floods", {
        "clearance_cm": v.quantize(wader - depth, "0.1")
    }


@C("vest_pockets:i tackle_items:i")
def fishing_vest_pockets(values: Values) -> CalcResult:
    """Fishing vest pocket provision against tackle items."""
    pockets = values.positive_int("vest_pockets")
    items = values.positive_int("tackle_items")
    return "pockets_ample" if pockets >= items else "pockets_short", {
        "items_per_pocket": v.quantize(Decimal(items) / pockets, "0.01")
    }


@C("sun_protection_bp:bp required_bp:bp")
def fishing_sun_protection(values: Values) -> CalcResult:
    """Sun protection share against the exposure requirement."""
    protection = values.integer("sun_protection_bp")
    required = values.integer("required_bp")
    return "sun_held" if protection >= required else "sun_exposed", {
        "margin_bp": protection - required
    }


@C("boot_sole_lugs:i lug_depth_mm")
def fishing_wading_grip(values: Values) -> CalcResult:
    """Wading boot lug count and depth for river grip."""
    lugs = values.positive_int("boot_sole_lugs")
    depth = values.positive("lug_depth_mm")
    return "grip_held" if lugs >= 20 and depth >= 5 else "grip_slips", {
        "total_lug_mm": v.quantize(depth * lugs, "0.1")
    }


@C("jacket_pocket_depth_cm fly_box_cm")
def fishing_fly_box_pocket(values: Values) -> CalcResult:
    """Jacket pocket depth against fly box size."""
    pocket = values.positive("jacket_pocket_depth_cm")
    box = values.positive("fly_box_cm")
    return "box_fits" if pocket >= box else "box_protrudes", {
        "margin_cm": v.quantize(pocket - box, "0.1")
    }


@C("thermal_layer_gsm:i water_temp_c")
def fishing_thermal_layer(values: Values) -> CalcResult:
    """Thermal layer weight against water temperature class."""
    gsm = values.positive_int("thermal_layer_gsm")
    temp = values.decimal("water_temp_c")
    return "thermal_held" if gsm >= 200 or temp >= 15 else "thermal_cold", {
        "gsm": gsm,
        "water_temp_c": v.quantize(temp, "0.1"),
    }


@C("rain_jacket_head_mm:i required_mm:i")
def fishing_rain_shell(values: Values) -> CalcResult:
    """Rain shell hydrostatic head against the requirement."""
    head = values.positive_int("rain_jacket_head_mm")
    required = values.positive_int("required_mm")
    return "shell_held" if head >= required else "shell_leaks", {"margin_mm": head - required}


@C("glove_finger_openings:i dexterity_required:i")
def fishing_glove_dexterity(values: Values) -> CalcResult:
    """Fingerless glove openings against dexterity need."""
    openings = values.nonnegative_int("glove_finger_openings")
    required = values.positive_int("dexterity_required")
    return "dexterity_held" if openings >= required else "dexterity_limited", {
        "margin": openings - required
    }


@C("harness_waist_cm waist_cm")
def climbing_harness_fit(values: Values) -> CalcResult:
    """Harness waist belt ease over waist measurement."""
    harness = values.positive("harness_waist_cm")
    waist = values.positive("waist_cm")
    ease = harness - waist
    return "harness_fits" if Decimal(0) <= ease <= 10 else "harness_off", {
        "ease_cm": v.quantize(ease, "0.1")
    }


@C("shoe_downturn_mm required_mm")
def climbing_shoe_downturn(values: Values) -> CalcResult:
    """Climbing shoe downturn against route requirement."""
    downturn = values.decimal("shoe_downturn_mm")
    required = values.positive("required_mm")
    return "downturn_aggressive" if downturn >= required else "downturn_flat", {
        "margin_mm": v.quantize(downturn - required, "0.01")
    }


@C("chalk_bag_volume_ml chalk_g")
def climbing_chalk_bag(values: Values) -> CalcResult:
    """Chalk bag volume against chalk carried."""
    volume = values.positive("chalk_bag_volume_ml")
    chalk = values.positive("chalk_g")
    return "chalk_ample" if volume >= chalk * 4 else "chalk_tight", {
        "ml_per_gram": v.quantize(volume / chalk, "0.01")
    }


@C("trouser_stretch_bp:bp required_bp:bp")
def climbing_trouser_stretch(values: Values) -> CalcResult:
    """Climbing trouser stretch against high-step requirement."""
    stretch = values.integer("trouser_stretch_bp")
    required = values.integer("required_bp")
    return "step_free" if stretch >= required else "step_restricted", {
        "margin_bp": stretch - required
    }


@C("rope_diameter_mm device_min_mm device_max_mm")
def climbing_rope_device(values: Values) -> CalcResult:
    """Rope diameter within the belay device range."""
    rope = values.positive("rope_diameter_mm")
    low = values.positive("device_min_mm")
    high = values.positive("device_max_mm")
    return "rope_compatible" if low <= rope <= high else "rope_incompatible", {
        "margin_low_mm": v.quantize(rope - low, "0.01"),
        "margin_high_mm": v.quantize(high - rope, "0.01"),
    }


@C("quickdraw_count:i route_bolts:i")
def climbing_quickdraw_count(values: Values) -> CalcResult:
    """Quickdraws carried against route bolt count."""
    draws = values.positive_int("quickdraw_count")
    bolts = values.positive_int("route_bolts")
    return "draws_ample" if draws >= bolts + 2 else "draws_short", {"margin": draws - bolts}


@C("helmet_circumference_cm head_circumference_cm")
def climbing_helmet_fit(values: Values) -> CalcResult:
    """Climbing helmet circumference ease over the head."""
    helmet = values.positive("helmet_circumference_cm")
    head = values.positive("head_circumference_cm")
    ease = helmet - head
    return "helmet_fits" if Decimal(0) <= ease <= 3 else "helmet_off", {
        "ease_cm": v.quantize(ease, "0.1")
    }


@C("approach_shoe_grip required_grip")
def climbing_approach_grip(values: Values) -> CalcResult:
    """Approach shoe grip coefficient against scramble requirement."""
    grip = values.decimal("approach_shoe_grip")
    required = values.positive("required_grip")
    return "grip_held" if grip >= required else "grip_slips", {
        "margin": v.quantize(grip - required, "0.001")
    }


@C("wetsuit_thickness_mm water_temp_c")
def surfing_wetsuit_thickness(values: Values) -> CalcResult:
    """Wetsuit thickness against water temperature class."""
    thickness = values.positive("wetsuit_thickness_mm")
    temp = values.decimal("water_temp_c")
    return "wetsuit_warm" if thickness >= 4 or temp >= 18 else "wetsuit_cold", {
        "mm_per_degree": v.quantize(thickness / max(temp, Decimal(1)), "0.001")
    }


@C("board_volume_litres surfer_weight_kg")
def surfing_board_volume(values: Values) -> CalcResult:
    """Board volume per kilogram of surfer weight."""
    volume = values.positive("board_volume_litres")
    weight = values.positive("surfer_weight_kg")
    ratio = volume / weight
    return "board_buoyant" if ratio >= Decimal("0.4") else "board_sink", {
        "litres_per_kg": v.quantize(ratio, "0.001")
    }


@C("leash_length_m board_length_m")
def surfing_leash_length(values: Values) -> CalcResult:
    """Leash length against board length."""
    leash = values.positive("leash_length_m")
    board = values.positive("board_length_m")
    return "leash_matched" if leash >= board else "leash_short", {
        "margin_m": v.quantize(leash - board, "0.01")
    }


@C("rashguard_upf:i required_upf:i")
def surfing_rashguard_upf(values: Values) -> CalcResult:
    """Rashguard UPF rating against sun requirement."""
    upf = values.positive_int("rashguard_upf")
    required = values.positive_int("required_upf")
    return "upf_held" if upf >= required else "upf_low", {"margin": upf - required}


@C("bootie_thickness_mm reef_sharpness:i")
def surfing_reef_booties(values: Values) -> CalcResult:
    """Reef bootie sole thickness against reef sharpness."""
    thickness = values.positive("bootie_thickness_mm")
    sharpness = values.positive_int("reef_sharpness")
    return "booties_held" if thickness >= sharpness else "booties_cut", {
        "margin_mm": v.quantize(thickness - sharpness, "0.01")
    }


@C("wax_tropical_bp:bp water_temp_c")
def surfing_wax_grade(values: Values) -> CalcResult:
    """Wax grade tropical share against water temperature."""
    share = values.integer("wax_tropical_bp")
    temp = values.decimal("water_temp_c")
    return "wax_matched" if (share >= 5000) == (temp >= 24) else "wax_mismatched", {
        "tropical_pct": v.quantize(Decimal(share) / 100, "0.01")
    }


@C("fin_count:i board_type:t")
def surfing_fin_setup(values: Values) -> CalcResult:
    """Fin count against board type setup."""
    fins = values.positive_int("fin_count")
    board = str(values["board_type"])
    expected = {"thruster": 3, "quad": 4, "single": 1}.get(board, 3)
    return "fin_setup_matched" if fins == expected else "fin_setup_off", {"expected_fins": expected}


@C("hood_thickness_mm water_temp_c")
def surfing_hood_thickness(values: Values) -> CalcResult:
    """Wetsuit hood thickness against cold water class."""
    thickness = values.decimal("hood_thickness_mm")
    temp = values.decimal("water_temp_c")
    return "hood_warm" if thickness >= 3 or temp >= 14 else "hood_cold", {
        "thickness_mm": v.quantize(thickness, "0.1")
    }


@C("foul_weather_head_mm:i required_mm:i")
def sailing_foul_weather(values: Values) -> CalcResult:
    """Foul weather gear hydrostatic head against requirement."""
    head = values.positive_int("foul_weather_head_mm")
    required = values.positive_int("required_mm")
    return "foulies_held" if head >= required else "foulies_leak", {"margin_mm": head - required}


@C("lifejacket_buoyancy_n required_n")
def sailing_lifejacket_buoyancy(values: Values) -> CalcResult:
    """Lifejacket buoyancy against offshore requirement."""
    buoyancy = values.positive("lifejacket_buoyancy_n")
    required = values.positive("required_n")
    return "buoyancy_held" if buoyancy >= required else "buoyancy_low", {
        "margin_n": v.quantize(buoyancy - required, "0.1")
    }


@C("deck_shoe_grip required_grip")
def sailing_deck_shoe_grip(values: Values) -> CalcResult:
    """Deck shoe wet grip coefficient against requirement."""
    grip = values.decimal("deck_shoe_grip")
    required = values.positive("required_grip")
    return "grip_held" if grip >= required else "grip_slips", {
        "margin": v.quantize(grip - required, "0.001")
    }


@C("salopette_height_cm torso_cm")
def sailing_salopette_height(values: Values) -> CalcResult:
    """Salopette bib height share of torso."""
    bib = values.positive("salopette_height_cm")
    torso = values.positive("torso_cm")
    return "bib_high" if bib >= torso / 2 else "bib_low", {"bib_share_pct": pct(bib, torso)}


@C("glove_grip_cn rope_tension_cn")
def sailing_rope_glove(values: Values) -> CalcResult:
    """Sailing glove grip against rope tension."""
    grip = values.positive("glove_grip_cn")
    tension = values.positive("rope_tension_cn")
    return "rope_held" if grip >= tension else "rope_slips", {
        "margin_cn": v.quantize(grip - tension, "0.1")
    }


@C("dry_bag_volume_litres gear_volume_litres")
def sailing_dry_bag(values: Values) -> CalcResult:
    """Dry bag volume against gear volume."""
    bag = values.positive("dry_bag_volume_litres")
    gear = values.positive("gear_volume_litres")
    return "gear_fits" if bag >= gear else "gear_overflows", {
        "margin_litres": v.quantize(bag - gear, "0.1")
    }


@C("thermal_layer_gsm:i sea_temp_c")
def sailing_thermal_layer(values: Values) -> CalcResult:
    """Thermal layer weight against sea temperature class."""
    gsm = values.positive_int("thermal_layer_gsm")
    temp = values.decimal("sea_temp_c")
    return "thermal_held" if gsm >= 200 or temp >= 18 else "thermal_cold", {"gsm": gsm}


@C("hat_retainer_cm head_circumference_cm")
def sailing_hat_retainer(values: Values) -> CalcResult:
    """Hat retainer cord length against head circumference."""
    cord = values.positive("hat_retainer_cm")
    head = values.positive("head_circumference_cm")
    return "hat_retained" if cord >= head else "hat_lost", {
        "margin_cm": v.quantize(cord - head, "0.1")
    }


MATERIAL_MODEL_CALCS: tuple[Calc, ...] = C.calcs
