"""Cloth-finishing arithmetic: shrinkage, calender, pile and shear.

Finishing decides the hand and dimensions the buyer measures. The
settings stated here -- residual shrinkage after sanforizing,
calender pressure, pile density after raising, blade life on the
shearing machine -- are the numbers a finishing range is set by.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range

C = grouped("production")


@C("initial_shrinkage_bp:bp sanforize_reduction_bp:bp tolerance_bp:bp=300")
def sanforize_residual_shrinkage(values: Values) -> CalcResult:
    """Residual shrinkage left after compressive sanforizing.

    Sanforizing pre-shrinks cloth so the garment does not; what
    remains against the buyer tolerance is the claim risk, stated
    in basis points the lab report already uses.
    """
    initial = values.bp_frac("initial_shrinkage_bp")
    reduction = values.bp_frac("sanforize_reduction_bp")
    tolerance = values.bp_frac("tolerance_bp")
    residual = initial * (1 - reduction)
    return "shrinkage_claim_risk" if residual > tolerance else "within_tolerance", {
        "residual_shrinkage_bp": v.quantize(residual * 10_000, "1"),
        "residual_shrinkage_pct": v.quantize(residual * 100),
        "tolerance_headroom_bp": v.quantize((tolerance - residual) * 10_000, "1"),
    }


@C("nip_force_kn roll_width_m gloss_target_gu")
def calender_pressure_gloss(values: Values) -> CalcResult:
    """Calender nip pressure per metre of roll width for gloss.

    Gloss comes from pressure at the nip spread over the cloth
    width; stating force per metre lets a narrow cloth run the
    same finish as a wide one without re-trialing the range.
    """
    nip_force = values.positive("nip_force_kn")
    roll_width = values.positive("roll_width_m")
    gloss_target = values.positive("gloss_target_gu")
    pressure = nip_force / roll_width
    return "high_gloss" if gloss_target >= 60 else "matte_finish", {
        "nip_pressure_kn_per_m": v.quantize(pressure),
        "force_per_cm_n": v.quantize(nip_force * 10 / roll_width),
        "gloss_target_gu": v.quantize(gloss_target),
    }


@C("pile_height_mm fibres_per_cm2 fabric_gsm")
def raising_pile_density(values: Values) -> CalcResult:
    """Raised pile mass from height, fibre count and cloth weight.

    Raising lifts fibre ends into a pile; its mass share of the
    cloth states whether the finish is a light brush or a fleece
    surface the dye recipe must then colour evenly.
    """
    pile_height = values.positive("pile_height_mm")
    fibres = values.positive("fibres_per_cm2")
    cloth_gsm = values.positive("fabric_gsm")
    pile_gsm = pile_height * fibres / 100
    return "fleece_pile" if pile_gsm > cloth_gsm / 4 else "brushed_surface", {
        "pile_gsm": v.quantize(pile_gsm),
        "pile_share_pct": v.quantize(pile_gsm * 100 / cloth_gsm),
        "total_gsm": v.quantize(cloth_gsm + pile_gsm),
    }


@C("blade_hours cloth_metres_per_hour regrind_cost_cents:m")
def shearing_blade_life(values: Values) -> CalcResult:
    """Cloth metres per shearing blade life and regrind cost rate.

    The shearing blade levels raised pile and dulls by metres run;
    cost per thousand metres is the finishing charge the style
    costing should carry for a sheared surface.
    """
    blade_hours = values.positive("blade_hours")
    metres_hour = values.positive("cloth_metres_per_hour")
    regrind_cost = values.positive_int("regrind_cost_cents")
    metres_per_blade = blade_hours * metres_hour
    return "short_blade_life" if blade_hours < 40 else "blade_life_ok", {
        "metres_per_blade": v.quantize(metres_per_blade, "1"),
        "regrind_cents_per_1000m": ceil(Decimal(regrind_cost) * 1000 / metres_per_blade),
        "blades_per_100km": v.quantize(Decimal(100_000) / metres_per_blade),
    }


@C("cloth_kg gas_mj_per_kg fabric_width_m speed_m_per_minute")
def singeing_gas_use(values: Values) -> CalcResult:
    """Singeing gas per kilogram and per metre of cloth run.

    Singeing burns surface fibre with a gas flame; energy per
    kilogram at the stated range speed is the utility figure the
    finishing cost and the carbon account both consume.
    """
    cloth_kg = values.positive("cloth_kg")
    gas_per_kg = values.positive("gas_mj_per_kg")
    cloth_width = values.positive("fabric_width_m")
    range_speed = values.positive("speed_m_per_minute")
    total_gas = cloth_kg * gas_per_kg
    return "gas_heavy" if gas_per_kg > 3 else "gas_lean", {
        "total_gas_mj": v.quantize(total_gas),
        "gas_mj_per_metre": v.quantize(total_gas / (range_speed * 60) * cloth_width),
        "run_minutes_at_speed": v.quantize(cloth_kg / cloth_width / range_speed * 10),
    }


@C("caustic_kg recovery_bp:bp cloth_kg")
def mercerize_caustic_recovery(values: Values) -> CalcResult:
    """Caustic recovered from mercerizing wash water for reuse.

    Mercerizing strength comes from caustic the wash then dilutes;
    the recovered share is bought once and reused, so net caustic
    per kilogram of cloth is the chemical cost that remains.
    """
    caustic_kg = values.positive("caustic_kg")
    recovery = values.bp_frac("recovery_bp")
    cloth_kg = values.positive("cloth_kg")
    recovered = caustic_kg * recovery
    return "recovery_strong" if recovery >= Decimal("0.7") else "caustic_lost", {
        "recovered_caustic_kg": v.quantize(recovered),
        "net_caustic_kg": v.quantize(caustic_kg - recovered),
        "net_caustic_per_kg_cloth": v.quantize((caustic_kg - recovered) / cloth_kg, "0.0001"),
    }


@C("input_length_m overfeed_bp:bp target_shrinkage_bp:bp")
def compacting_overfeed(values: Values) -> CalcResult:
    """Compacted length from overfeed against the shrinkage target.

    Compacting feeds cloth faster than it leaves, packing length
    into the fabric; the overfeed that matches the residual
    shrinkage target is the setting that survives the first wash.
    """
    input_length = values.positive("input_length_m")
    overfeed = values.bp_frac("overfeed_bp")
    target = values.bp_frac("target_shrinkage_bp")
    output_length = input_length / (1 + overfeed)
    return "over_compacted" if overfeed > target * 2 else "compacted", {
        "output_length_m": v.quantize(output_length),
        "length_packed_m": v.quantize(input_length - output_length),
        "overfeed_over_target_bp": v.quantize((overfeed - target) * 10_000, "1"),
    }


@C("grey_width_cm finished_width_cm stretch_bp:bp")
def stentering_width_set(values: Values) -> CalcResult:
    """Stenter width setting stretch from grey to finished width.

    The stenter pins cloth to its finished width under heat; stretch
    beyond the stated limit thins the fabric and the GSM the buyer
    measures falls with it.
    """
    grey_width = values.positive("grey_width_cm")
    finished_width = values.positive("finished_width_cm")
    stretch_limit = values.bp_frac("stretch_bp")
    stretch = (finished_width - grey_width) / grey_width
    return "over_stretched" if stretch > stretch_limit else "width_set", {
        "width_stretch_pct": v.quantize(stretch * 100),
        "width_gain_cm": v.quantize(finished_width - grey_width),
        "gsm_thinning_pct": v.quantize(stretch * 100 / (1 + stretch)),
    }


@C("oven_length_m speed_m_per_minute target_dwell_seconds")
def heat_setting_dwell(values: Values) -> CalcResult:
    """Heat-setting dwell time from oven length and range speed.

    Synthetic cloth sets its dimensions only if it dwells at
    temperature long enough; dwell below target is shrinkage the
    garment shows after pressing, not on the range.
    """
    oven_length = values.positive("oven_length_m")
    range_speed = values.positive("speed_m_per_minute")
    target_dwell = values.positive("target_dwell_seconds")
    dwell = oven_length / range_speed * 60
    return "under_set" if dwell < target_dwell else "heat_set", {
        "dwell_seconds": v.quantize(dwell),
        "dwell_margin_seconds": v.quantize(dwell - target_dwell),
        "max_speed_for_target": v.quantize(oven_length * 60 / target_dwell),
    }


@C("coating_gsm fabric_gsm solids_bp:bp")
def coating_add_on(values: Values) -> CalcResult:
    """Dry coating add-on and wet paste needed at stated solids.

    Coating weight is bought as paste but measured dry on cloth;
    the solids share converts the recipe to the add-on the buyer
    specification and the water load both depend on.
    """
    coating_gsm = values.positive("coating_gsm")
    base_gsm = values.positive("fabric_gsm")
    solids = values.bp_frac("solids_bp")
    if solids <= 0:
        raise out_of_range("solids_bp must be positive", field="solids_bp")
    wet_paste = coating_gsm / solids
    return "heavy_coating" if coating_gsm > base_gsm / 2 else "light_coating", {
        "wet_paste_gsm": v.quantize(wet_paste),
        "water_to_dry_gsm": v.quantize(wet_paste - coating_gsm),
        "coated_gsm": v.quantize(base_gsm + coating_gsm),
    }


@C("bond_strength_n_per_cm required_n_per_cm width_cm")
def lamination_bond_strength(values: Values) -> CalcResult:
    """Lamination bond margin against the peel requirement.

    A laminated fabric fails by peeling at the bond line; margin
    over the requirement across the full width states whether the
    adhesive choice survives washing or delaminates in wear.
    """
    bond_strength = values.positive("bond_strength_n_per_cm")
    required_bond = values.positive("required_n_per_cm")
    bond_width = values.positive("width_cm")
    bond_margin = bond_strength - required_bond
    return "delamination_risk" if bond_margin < 0 else "bond_holds", {
        "bond_margin_n_per_cm": v.quantize(bond_margin),
        "margin_pct": v.quantize(bond_margin * 100 / required_bond),
        "total_peel_force_n": v.quantize(bond_strength * bond_width),
    }


@C("recovery_angle_degrees folded_angle_degrees=180")
def crease_recovery_angle(values: Values) -> CalcResult:
    """Crease recovery as the share of the fold angle recovered.

    Wrinkle resistance is measured by how far a folded specimen
    opens again; the recovered share of the fold is the grade the
    easy-care claim on the care label rests on.
    """
    recovery_angle = values.positive("recovery_angle_degrees")
    folded_angle = values.positive("folded_angle_degrees")
    if recovery_angle > folded_angle:
        raise out_of_range("recovery cannot exceed the fold angle", field="recovery_angle_degrees")
    recovery_share = recovery_angle / folded_angle
    return "easy_care" if recovery_share >= Decimal("0.75") else "creases", {
        "recovery_pct": v.quantize(recovery_share * 100),
        "unrecovered_degrees": v.quantize(folded_angle - recovery_angle),
        "recovery_angle_degrees": v.quantize(recovery_angle),
    }


@C("fill_power:i garment_volume_litres")
def down_fill_weight(values: Values) -> CalcResult:
    """Down grams to fill a garment volume at a stated fill power.

    Fill power is cubic inches lofted by one ounce, so volume in
    cubic inches over fill power is ounces; converted to grams it
    is the fill weight the baffle stations weigh out per garment.
    """
    fill_power = values.positive_int("fill_power")
    volume_litres = values.positive("garment_volume_litres")
    cubic_inches = volume_litres * Decimal("61.024")
    ounces = cubic_inches / fill_power
    grams = ounces * Decimal("28.35")
    return "fill_heavy" if grams > 400 else "fill_standard", {
        "cubic_inches": v.quantize(cubic_inches, "0.1"),
        "fill_ounces": v.quantize(ounces),
        "fill_grams": v.quantize(grams, "0.1"),
    }


@C("thickness_mm conductivity_w_mk")
def insulation_clo_value(values: Values) -> CalcResult:
    """Clo insulation value from layer thickness and conductivity.

    Thermal resistance is thickness over conductivity; one clo is
    0.155 of resistance, so the quotient states warmth on the
    scale buyers specify for winter outerwear.
    """
    thickness_mm = values.positive("thickness_mm")
    conductivity = values.positive("conductivity_w_mk")
    resistance = (thickness_mm / 1000) / conductivity
    clo = resistance / Decimal("0.155")
    return "insulation_warm" if clo >= 2 else "insulation_light", {
        "thermal_resistance": v.quantize(resistance, "0.001"),
        "clo": v.quantize(clo),
        "thickness_cm": v.quantize(thickness_mm / 10),
    }


@C("chambers:i fill_grams_total tolerance_bp:bp")
def baffle_chamber_fill(values: Values) -> CalcResult:
    """Fill grams per baffle chamber and the weighing tolerance band.

    Total fill over chambers is the station target; the tolerance
    band around it states how far a chamber may drift before cold
    spots show on the thermal image.
    """
    chambers = values.positive_int("chambers")
    total_grams = values.positive("fill_grams_total")
    tolerance = values.bp_frac("tolerance_bp")
    per_chamber = total_grams / chambers
    band = per_chamber * tolerance
    return "chambers_many" if chambers > 24 else "chambers_standard", {
        "grams_per_chamber": v.quantize(per_chamber, "0.1"),
        "tolerance_grams": v.quantize(band, "0.1"),
        "low_grams": v.quantize(per_chamber - band, "0.1"),
        "high_grams": v.quantize(per_chamber + band, "0.1"),
    }


@C("shell_area_m2 shell_gsm waste_bp:bp")
def shell_fabric_weight(values: Values) -> CalcResult:
    """Shell fabric grams per garment including cutting waste.

    Area times GSM is net shell weight; grossing up by the waste
    share states what the cutting room actually consumes, which
    is the figure fabric purchasing must cover.
    """
    area = values.positive("shell_area_m2")
    gsm = values.positive("shell_gsm")
    waste = values.bp_frac("waste_bp")
    net_grams = area * gsm
    gross_grams = net_grams * (1 + waste)
    return "shell_heavy" if gross_grams > 300 else "shell_light", {
        "net_grams": v.quantize(net_grams, "0.1"),
        "gross_grams": v.quantize(gross_grams, "0.1"),
        "waste_grams": v.quantize(gross_grams - net_grams, "0.1"),
    }


@C("seam_metres_per_garment garments:i waste_bp:bp roll_length_m")
def seam_tape_requirement(values: Values) -> CalcResult:
    """Seam-sealing tape metres and rolls for a waterproof order.

    Tape follows every sealed seam, so per-garment metres times
    garments grossed for waste over roll length states the rolls
    to order; a part roll still has to be bought whole.
    """
    seam_metres = values.positive("seam_metres_per_garment")
    garments = values.positive_int("garments")
    waste = values.bp_frac("waste_bp")
    roll_length = values.positive("roll_length_m")
    net_metres = seam_metres * Decimal(garments)
    gross_metres = net_metres * (1 + waste)
    rolls = ceil(gross_metres / roll_length)
    return "tape_large_order" if rolls > 50 else "tape_standard", {
        "net_metres": v.quantize(net_metres, "0.1"),
        "gross_metres": v.quantize(gross_metres, "0.1"),
        "rolls": rolls,
    }


@C("hydrostatic_head_mm:i required_head_mm:i")
def waterproof_head_grade(values: Values) -> CalcResult:
    """Hydrostatic head margin over the buyer's waterproof requirement.

    Head in millimetres is the water column the shell resists;
    margin over requirement states whether seam sealing or the
    membrane itself is the weak point in rain testing.
    """
    head = values.positive_int("hydrostatic_head_mm")
    required = values.positive_int("required_head_mm")
    margin = head - required
    return "waterproof_held" if margin >= 0 else "waterproof_short", {
        "margin_mm": margin,
        "margin_pct": v.quantize(Decimal(margin) * 100 / required),
        "head_metres": v.quantize(Decimal(head) / 1000),
    }


@C("mvtr_g_m2_day:i required_mvtr:i")
def breathability_mvtr_grade(values: Values) -> CalcResult:
    """Moisture vapour transmission against the breathability requirement.

    MVTR states grams of vapour escaping per square metre a day;
    the ratio to requirement separates a rain shell that breathes
    from one that merely keeps rain out and sweat in.
    """
    mvtr = values.positive_int("mvtr_g_m2_day")
    required = values.positive_int("required_mvtr")
    ratio = Decimal(mvtr) / required
    return "breathable" if ratio >= 1 else "clammy", {
        "mvtr_ratio": v.quantize(ratio, "0.001"),
        "surplus_g_m2_day": mvtr - required,
        "surplus_pct": v.quantize((ratio - 1) * 100),
    }


@C("zip_length_cm rate_cents_per_cm:m garments:i")
def waterproof_zip_cost(values: Values) -> CalcResult:
    """Waterproof zip cost per garment and across the order.

    Coated zips price by length, so centimetres times the rate is
    the per-garment trim cost buyers challenge first; across the
    order it states the purchase commitment.
    """
    zip_cm = values.positive("zip_length_cm")
    rate_cents = values.positive_int("rate_cents_per_cm")
    garments = values.positive_int("garments")
    per_garment = ceil(zip_cm * rate_cents)
    return "zip_dear" if per_garment > 300 else "zip_standard", {
        "cents_per_garment": per_garment,
        "order_cost_cents": per_garment * garments,
        "zip_metres_total": v.quantize(zip_cm * garments / 100, "0.1"),
    }


@C("train_length_m skirt_length_m")
def bridal_train_proportion(values: Values) -> CalcResult:
    """Train length proportion of skirt length by style class."""
    train = values.decimal("train_length_m")
    skirt = values.positive("skirt_length_m")
    return "train_cathedral" if train >= skirt else "train_chapel", {
        "train_ratio": v.quantize(train / skirt, "0.001")
    }


@C("veil_length_cm bride_height_cm")
def bridal_veil_length(values: Values) -> CalcResult:
    """Veil length against bride height for fingertip or floor class."""
    veil = values.positive("veil_length_cm")
    height = values.positive("bride_height_cm")
    return "veil_floor" if veil >= height else "veil_fingertip", {
        "veil_share_pct": pct(veil, height)
    }


@C("beading_hours bead_count:i")
def bridal_beading_rate(values: Values) -> CalcResult:
    """Hand-beading rate from hours worked and beads applied."""
    hours = values.positive("beading_hours")
    beads = values.positive_int("bead_count")
    rate = Decimal(beads) / hours
    return "beading_dense" if rate >= 500 else "beading_standard", {
        "beads_per_hour": v.quantize(rate, "0.1")
    }


@C("lace_metres applique_count:i motif_length_cm")
def bridal_lace_applique(values: Values) -> CalcResult:
    """Lace applique motifs cut from the stated lace length."""
    lace = values.positive("lace_metres")
    count = values.positive_int("applique_count")
    motif = values.positive("motif_length_cm")
    needed = motif * count / 100
    return "lace_sufficient" if lace >= needed else "lace_short", {
        "needed_metres": v.quantize(needed, "0.01"),
        "margin_metres": v.quantize(lace - needed, "0.01"),
    }


@C("corsetry_bones:i bone_length_cm")
def bridal_corsetry_boning(values: Values) -> CalcResult:
    """Total boning length across the corsetry channels."""
    bones = values.positive_int("corsetry_bones")
    length = values.positive("bone_length_cm")
    total = length * bones
    return "corsetry_structured" if bones >= 12 else "corsetry_light", {
        "total_boning_cm": v.quantize(total, "0.1")
    }


@C("bustle_points:i train_weight_kg")
def bridal_bustle_load(values: Values) -> CalcResult:
    """Train weight carried per bustle point."""
    points = values.positive_int("bustle_points")
    weight = values.positive("train_weight_kg")
    per_point = weight / points
    return "bustle_secure" if per_point <= Decimal("0.5") else "bustle_strained", {
        "kg_per_point": v.quantize(per_point, "0.001")
    }


@C("fitting_count:i alteration_hours")
def bridal_fitting_schedule(values: Values) -> CalcResult:
    """Alteration hours per fitting across the schedule."""
    fittings = values.positive_int("fitting_count")
    hours = values.positive("alteration_hours")
    return "fittings_intensive" if fittings >= 4 else "fittings_standard", {
        "hours_per_fitting": v.quantize(hours / fittings, "0.01")
    }


@C("satin_gsm:i required_gsm:i")
def bridal_satin_weight(values: Values) -> CalcResult:
    """Satin weight against the gown structure requirement."""
    gsm = values.positive_int("satin_gsm")
    required = values.positive_int("required_gsm")
    return "satin_structured" if gsm >= required else "satin_fluid", {"margin_gsm": gsm - required}


@C("chest_cm jacket_chest_cm ease_cm")
def tailoring_chest_ease(values: Values) -> CalcResult:
    """Jacket chest ease over body chest against the house ease."""
    chest = values.positive("chest_cm")
    jacket = values.positive("jacket_chest_cm")
    ease = values.decimal("ease_cm")
    actual = jacket - chest
    return "chest_ease_held" if actual >= ease else "chest_tight", {
        "actual_ease_cm": v.quantize(actual, "0.1"),
        "margin_cm": v.quantize(actual - ease, "0.1"),
    }


@C("shoulder_cm jacket_shoulder_cm")
def tailoring_shoulder_line(values: Values) -> CalcResult:
    """Jacket shoulder extension beyond the natural shoulder."""
    shoulder = values.positive("shoulder_cm")
    jacket = values.positive("jacket_shoulder_cm")
    return "shoulder_extended" if jacket > shoulder else "shoulder_natural", {
        "extension_cm": v.quantize(jacket - shoulder, "0.1")
    }


@C("sleeve_length_cm shirt_cuff_cm")
def tailoring_cuff_show(values: Values) -> CalcResult:
    """Shirt cuff showing beyond the jacket sleeve."""
    sleeve = values.positive("sleeve_length_cm")
    cuff = values.positive("shirt_cuff_cm")
    show = cuff - sleeve
    return "cuff_shows" if Decimal(1) <= show <= 2 else "cuff_hidden", {
        "show_cm": v.quantize(show, "0.1")
    }


@C("lapel_width_cm chest_cm")
def tailoring_lapel_proportion(values: Values) -> CalcResult:
    """Lapel width proportion of chest measurement."""
    lapel = values.positive("lapel_width_cm")
    chest = values.positive("chest_cm")
    return "lapel_wide" if lapel >= 9 else "lapel_standard", {"lapel_share_pct": pct(lapel, chest)}


@C("button_stance_cm torso_cm")
def tailoring_button_stance(values: Values) -> CalcResult:
    """Button stance position as a share of torso length."""
    stance = values.positive("button_stance_cm")
    torso = values.positive("torso_cm")
    return "stance_high" if stance < torso / 2 else "stance_low", {
        "stance_share_pct": pct(stance, torso)
    }


@C("trouser_break_cm shoe_height_cm")
def tailoring_trouser_break(values: Values) -> CalcResult:
    """Trouser hem break over the shoe."""
    break_cm = values.decimal("trouser_break_cm")
    shoe = values.positive("shoe_height_cm")
    return "break_full" if break_cm >= shoe / 2 else "break_no_break", {
        "break_ratio": v.quantize(break_cm / shoe, "0.001")
    }


@C("canvas_layers:i chest_cm")
def tailoring_canvas_structure(values: Values) -> CalcResult:
    """Canvas layers against chest size for structure class."""
    layers = values.positive_int("canvas_layers")
    chest = values.positive("chest_cm")
    return "canvas_full" if layers >= 3 else "canvas_half", {
        "layers": layers,
        "chest_cm": v.quantize(chest, "0.1"),
    }


@C("vent_length_cm jacket_length_cm")
def tailoring_vent_length(values: Values) -> CalcResult:
    """Side vent length share of jacket length."""
    vent = values.positive("vent_length_cm")
    jacket = values.positive("jacket_length_cm")
    return "vent_long" if vent >= jacket / 4 else "vent_short", {
        "vent_share_pct": pct(vent, jacket)
    }


@C("insulation_gsm:i temperature_c:s")
def ski_insulation_rating(values: Values) -> CalcResult:
    """Insulation weight against the rated temperature class."""
    gsm = values.positive_int("insulation_gsm")
    temp = values.decimal("temperature_c")
    return "ski_warm" if gsm >= 100 and temp <= -10 else "ski_standard", {
        "gsm_per_degree": v.quantize(Decimal(gsm) / max(abs(temp), Decimal(1)), "0.01")
    }


@C("powder_skirt_cm waist_cm")
def ski_powder_skirt(values: Values) -> CalcResult:
    """Powder skirt circumference ease over the waist."""
    skirt = values.positive("powder_skirt_cm")
    waist = values.positive("waist_cm")
    return "powder_sealed" if skirt >= waist else "powder_open", {
        "ease_cm": v.quantize(skirt - waist, "0.1")
    }


@C("pit_zip_cm torso_cm")
def ski_pit_zip_ventilation(values: Values) -> CalcResult:
    """Underarm vent zip share of torso length."""
    zip_cm = values.positive("pit_zip_cm")
    torso = values.positive("torso_cm")
    return "vent_ample" if zip_cm >= 30 else "vent_limited", {"zip_share_pct": pct(zip_cm, torso)}


@C("helmet_circumference_cm hood_circumference_cm")
def ski_helmet_hood_fit(values: Values) -> CalcResult:
    """Hood circumference clearance over the helmet."""
    helmet = values.positive("helmet_circumference_cm")
    hood = values.positive("hood_circumference_cm")
    return "hood_fits_helmet" if hood >= helmet else "hood_tight", {
        "clearance_cm": v.quantize(hood - helmet, "0.1")
    }


@C("gaiter_height_cm boot_height_cm")
def ski_boot_gaiter(values: Values) -> CalcResult:
    """Internal gaiter height against boot shaft height."""
    gaiter = values.positive("gaiter_height_cm")
    boot = values.positive("boot_height_cm")
    return "gaiter_seals" if gaiter >= boot else "gaiter_short", {
        "margin_cm": v.quantize(gaiter - boot, "0.1")
    }


@C("pocket_count:i pass_pocket_cm")
def ski_pass_pocket(values: Values) -> CalcResult:
    """Ski pass pocket provision and card fit."""
    pockets = values.positive_int("pocket_count")
    pass_pocket = values.positive("pass_pocket_cm")
    return "pass_ready" if pass_pocket >= 9 else "pass_tight", {
        "pockets": pockets,
        "margin_cm": v.quantize(pass_pocket - 9, "0.1"),
    }


@C("cuff_adjustment_cm wrist_cm")
def ski_cuff_adjustment(values: Values) -> CalcResult:
    """Cuff adjustment range over glove wrist circumference."""
    adjustment = values.positive("cuff_adjustment_cm")
    wrist = values.positive("wrist_cm")
    return "cuff_adjusts" if adjustment >= wrist / 4 else "cuff_fixed", {
        "adjustment_share_pct": pct(adjustment, wrist)
    }


@C("bib_height_cm torso_cm")
def ski_bib_height(values: Values) -> CalcResult:
    """Bib trouser height share of torso for powder protection."""
    bib = values.positive("bib_height_cm")
    torso = values.positive("torso_cm")
    return "bib_high" if bib >= torso / 2 else "bib_low", {"bib_share_pct": pct(bib, torso)}


CLOTH_FINISHING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
