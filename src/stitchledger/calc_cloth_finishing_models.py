"""Cloth-finishing arithmetic: shrinkage, calender, pile and shear.

Finishing decides the hand and dimensions the buyer measures. The
settings stated here -- residual shrinkage after sanforizing,
calender pressure, pile density after raising, blade life on the
shearing machine -- are the numbers a finishing range is set by.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped
from stitchledger.errors import out_of_range

C = grouped("production")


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


C.models(
    "sanforize-residual-shrinkage|initial_shrinkage_bp:bp sanforize_reduction_bp:bp "
    "tolerance_bp:bp=300|initial:bp_frac:initial_shrinkage_bp,"
    "reduction:bp_frac:sanforize_reduction_bp,tolerance:bp_frac:tolerance_bp|residual=initial "
    "* (1 - reduction)|shrinkage_claim_risk within_tolerance residual > tolerance|"
    "residual_shrinkage_bp=v.quantize(residual * 10000, '1');"
    "residual_shrinkage_pct=v.quantize(residual * 100);"
    "tolerance_headroom_bp=v.quantize((tolerance - residual) * 10000, '1')|Residual shrinkage "
    "left after compressive sanforizing.~Sanforizing pre-shrinks cloth so the garment does not,"
    " what remains against the buyer tolerance is the claim risk, stated in basis points the "
    "lab report already uses.",
    "calender-pressure-gloss|nip_force_kn roll_width_m gloss_target_gu|"
    "nip_force:positive:nip_force_kn,roll_width:positive:roll_width_m,"
    "gloss_target:positive:gloss_target_gu|pressure=nip_force / roll_width|high_gloss "
    "matte_finish gloss_target >= 60|nip_pressure_kn_per_m=v.quantize(pressure);"
    "force_per_cm_n=v.quantize(nip_force * 10 / roll_width);"
    "gloss_target_gu=v.quantize(gloss_target)|Calender nip pressure per metre of roll width "
    "for gloss.~Gloss comes from pressure at the nip spread over the cloth width, stating "
    "force per metre lets a narrow cloth run the same finish as a wide one without re-trialing "
    "the range.",
    "raising-pile-density|pile_height_mm fibres_per_cm2 fabric_gsm|"
    "pile_height:positive:pile_height_mm,fibres:positive:fibres_per_cm2,"
    "cloth_gsm:positive:fabric_gsm|pile_gsm=pile_height * fibres / 100|fleece_pile "
    "brushed_surface pile_gsm > cloth_gsm / 4|pile_gsm=v.quantize(pile_gsm);"
    "pile_share_pct=v.quantize(pile_gsm * 100 / cloth_gsm);total_gsm=v.quantize(cloth_gsm + "
    "pile_gsm)|Raised pile mass from height, fibre count and cloth weight.~Raising lifts fibre "
    "ends into a pile, its mass share of the cloth states whether the finish is a light brush "
    "or a fleece surface the dye recipe must then colour evenly.",
    "shearing-blade-life|blade_hours cloth_metres_per_hour regrind_cost_cents:m|"
    "blade_hours:positive:blade_hours,metres_hour:positive:cloth_metres_per_hour,"
    "regrind_cost:positive_int:regrind_cost_cents|metres_per_blade=blade_hours * metres_hour|"
    "short_blade_life blade_life_ok blade_hours < 40|"
    "metres_per_blade=v.quantize(metres_per_blade, '1');"
    "regrind_cents_per_1000m=ceil(Decimal(regrind_cost) * 1000 / metres_per_blade);"
    "blades_per_100km=v.quantize(Decimal(100000) / metres_per_blade)|Cloth metres per shearing "
    "blade life and regrind cost rate.~The shearing blade levels raised pile and dulls by "
    "metres run, cost per thousand metres is the finishing charge the style costing should "
    "carry for a sheared surface.",
    "singeing-gas-use|cloth_kg gas_mj_per_kg fabric_width_m speed_m_per_minute|"
    "cloth_kg:positive:cloth_kg,gas_per_kg:positive:gas_mj_per_kg,"
    "cloth_width:positive:fabric_width_m,range_speed:positive:speed_m_per_minute|"
    "total_gas=cloth_kg * gas_per_kg|gas_heavy gas_lean gas_per_kg > 3|"
    "total_gas_mj=v.quantize(total_gas);gas_mj_per_metre=v.quantize(total_gas / (range_speed * "
    "60) * cloth_width);run_minutes_at_speed=v.quantize(cloth_kg / cloth_width / range_speed * "
    "10)|Singeing gas per kilogram and per metre of cloth run.~Singeing burns surface fibre "
    "with a gas flame, energy per kilogram at the stated range speed is the utility figure the "
    "finishing cost and the carbon account both consume.",
    "mercerize-caustic-recovery|caustic_kg recovery_bp:bp cloth_kg|"
    "caustic_kg:positive:caustic_kg,recovery:bp_frac:recovery_bp,cloth_kg:positive:cloth_kg|"
    "recovered=caustic_kg * recovery|recovery_strong caustic_lost recovery >= Decimal('0.7')|"
    "recovered_caustic_kg=v.quantize(recovered);net_caustic_kg=v.quantize(caustic_kg - "
    "recovered);net_caustic_per_kg_cloth=v.quantize((caustic_kg - recovered) / cloth_kg, "
    "'0.0001')|Caustic recovered from mercerizing wash water for reuse.~Mercerizing strength "
    "comes from caustic the wash then dilutes, the recovered share is bought once and reused, "
    "so net caustic per kilogram of cloth is the chemical cost that remains.",
    "compacting-overfeed|input_length_m overfeed_bp:bp target_shrinkage_bp:bp|"
    "input_length:positive:input_length_m,overfeed:bp_frac:overfeed_bp,"
    "target:bp_frac:target_shrinkage_bp|output_length=input_length / (1 + overfeed)|"
    "over_compacted compacted overfeed > target * 2|output_length_m=v.quantize(output_length);"
    "length_packed_m=v.quantize(input_length - output_length);"
    "overfeed_over_target_bp=v.quantize((overfeed - target) * 10000, '1')|Compacted length "
    "from overfeed against the shrinkage target.~Compacting feeds cloth faster than it leaves, "
    "packing length into the fabric, the overfeed that matches the residual shrinkage target "
    "is the setting that survives the first wash.",
    "stentering-width-set|grey_width_cm finished_width_cm stretch_bp:bp|"
    "grey_width:positive:grey_width_cm,finished_width:positive:finished_width_cm,"
    "stretch_limit:bp_frac:stretch_bp|stretch=(finished_width - grey_width) / grey_width|"
    "over_stretched width_set stretch > stretch_limit|width_stretch_pct=v.quantize(stretch * "
    "100);width_gain_cm=v.quantize(finished_width - grey_width);"
    "gsm_thinning_pct=v.quantize(stretch * 100 / (1 + stretch))|Stenter width setting stretch "
    "from grey to finished width.~The stenter pins cloth to its finished width under heat, "
    "stretch beyond the stated limit thins the fabric and the GSM the buyer measures falls "
    "with it.",
    "heat-setting-dwell|oven_length_m speed_m_per_minute target_dwell_seconds|"
    "oven_length:positive:oven_length_m,range_speed:positive:speed_m_per_minute,"
    "target_dwell:positive:target_dwell_seconds|dwell=oven_length / range_speed * 60|under_set "
    "heat_set dwell < target_dwell|dwell_seconds=v.quantize(dwell);"
    "dwell_margin_seconds=v.quantize(dwell - target_dwell);"
    "max_speed_for_target=v.quantize(oven_length * 60 / target_dwell)|Heat-setting dwell time "
    "from oven length and range speed.~Synthetic cloth sets its dimensions only if it dwells "
    "at temperature long enough, dwell below target is shrinkage the garment shows after "
    "pressing, not on the range.",
    "lamination-bond-strength|bond_strength_n_per_cm required_n_per_cm width_cm|"
    "bond_strength:positive:bond_strength_n_per_cm,required_bond:positive:required_n_per_cm,"
    "bond_width:positive:width_cm|bond_margin=bond_strength - required_bond|delamination_risk "
    "bond_holds bond_margin < 0|bond_margin_n_per_cm=v.quantize(bond_margin);"
    "margin_pct=v.quantize(bond_margin * 100 / required_bond);"
    "total_peel_force_n=v.quantize(bond_strength * bond_width)|Lamination bond margin against "
    "the peel requirement.~A laminated fabric fails by peeling at the bond line, margin over "
    "the requirement across the full width states whether the adhesive choice survives washing "
    "or delaminates in wear.",
    "down-fill-weight|fill_power:i garment_volume_litres|fill_power:positive_int:fill_power,"
    "volume_litres:positive:garment_volume_litres|cubic_inches=volume_litres * "
    "Decimal('61.024');ounces=cubic_inches / fill_power;grams=ounces * Decimal('28.35')|"
    "fill_heavy fill_standard grams > 400|cubic_inches=v.quantize(cubic_inches, '0.1');"
    "fill_ounces=v.quantize(ounces);fill_grams=v.quantize(grams, '0.1')|Down grams to fill a "
    "garment volume at a stated fill power.~Fill power is cubic inches lofted by one ounce, so "
    "volume in cubic inches over fill power is ounces, converted to grams it is the fill "
    "weight the baffle stations weigh out per garment.",
    "insulation-clo-value|thickness_mm conductivity_w_mk|thickness_mm:positive:thickness_mm,"
    "conductivity:positive:conductivity_w_mk|resistance=thickness_mm / 1000 / conductivity;"
    "clo=resistance / Decimal('0.155')|insulation_warm insulation_light clo >= 2|"
    "thermal_resistance=v.quantize(resistance, '0.001');clo=v.quantize(clo);"
    "thickness_cm=v.quantize(thickness_mm / 10)|Clo insulation value from layer thickness and "
    "conductivity.~Thermal resistance is thickness over conductivity, one clo is 0.155 of "
    "resistance, so the quotient states warmth on the scale buyers specify for winter "
    "outerwear.",
    "baffle-chamber-fill|chambers:i fill_grams_total tolerance_bp:bp|"
    "chambers:positive_int:chambers,total_grams:positive:fill_grams_total,"
    "tolerance:bp_frac:tolerance_bp|per_chamber=total_grams / chambers;band=per_chamber * "
    "tolerance|chambers_many chambers_standard chambers > 24|"
    "grams_per_chamber=v.quantize(per_chamber, '0.1');tolerance_grams=v.quantize(band, '0.1');"
    "low_grams=v.quantize(per_chamber - band, '0.1');high_grams=v.quantize(per_chamber + band, "
    "'0.1')|Fill grams per baffle chamber and the weighing tolerance band.~Total fill over "
    "chambers is the station target, the tolerance band around it states how far a chamber may "
    "drift before cold spots show on the thermal image.",
    "shell-fabric-weight|shell_area_m2 shell_gsm waste_bp:bp|area:positive:shell_area_m2,"
    "gsm:positive:shell_gsm,waste:bp_frac:waste_bp|net_grams=area * gsm;gross_grams=net_grams "
    "* (1 + waste)|shell_heavy shell_light gross_grams > 300|net_grams=v.quantize(net_grams, "
    "'0.1');gross_grams=v.quantize(gross_grams, '0.1');waste_grams=v.quantize(gross_grams - "
    "net_grams, '0.1')|Shell fabric grams per garment including cutting waste.~Area times GSM "
    "is net shell weight, grossing up by the waste share states what the cutting room actually "
    "consumes, which is the figure fabric purchasing must cover.",
    "seam-tape-requirement|seam_metres_per_garment garments:i waste_bp:bp roll_length_m|"
    "seam_metres:positive:seam_metres_per_garment,garments:positive_int:garments,"
    "waste:bp_frac:waste_bp,roll_length:positive:roll_length_m|net_metres=seam_metres * "
    "Decimal(garments);gross_metres=net_metres * (1 + waste);rolls=ceil(gross_metres / "
    "roll_length)|tape_large_order tape_standard rolls > 50|net_metres=v.quantize(net_metres, "
    "'0.1');gross_metres=v.quantize(gross_metres, '0.1');rolls=rolls|Seam-sealing tape metres "
    "and rolls for a waterproof order.~Tape follows every sealed seam, so per-garment metres "
    "times garments grossed for waste over roll length states the rolls to order, a part roll "
    "still has to be bought whole.",
    "waterproof-head-grade|hydrostatic_head_mm:i required_head_mm:i|"
    "head:positive_int:hydrostatic_head_mm,required:positive_int:required_head_mm|margin=head "
    "- required|waterproof_held waterproof_short margin >= 0|margin_mm=margin;"
    "margin_pct=v.quantize(Decimal(margin) * 100 / required);"
    "head_metres=v.quantize(Decimal(head) / 1000)|Hydrostatic head margin over the buyer's "
    "waterproof requirement.~Head in millimetres is the water column the shell resists, margin "
    "over requirement states whether seam sealing or the membrane itself is the weak point in "
    "rain testing.",
    "breathability-mvtr-grade|mvtr_g_m2_day:i required_mvtr:i|mvtr:positive_int:mvtr_g_m2_day,"
    "required:positive_int:required_mvtr|ratio=Decimal(mvtr) / required|breathable clammy "
    "ratio >= 1|mvtr_ratio=v.quantize(ratio, '0.001');surplus_g_m2_day=mvtr - required;"
    "surplus_pct=v.quantize((ratio - 1) * 100)|Moisture vapour transmission against the "
    "breathability requirement.~MVTR states grams of vapour escaping per square metre a day, "
    "the ratio to requirement separates a rain shell that breathes from one that merely keeps "
    "rain out and sweat in.",
    "waterproof-zip-cost|zip_length_cm rate_cents_per_cm:m garments:i|"
    "zip_cm:positive:zip_length_cm,rate_cents:positive_int:rate_cents_per_cm,"
    "garments:positive_int:garments|per_garment=ceil(zip_cm * rate_cents)|zip_dear "
    "zip_standard per_garment > 300|cents_per_garment=per_garment;order_cost_cents=per_garment "
    "* garments;zip_metres_total=v.quantize(zip_cm * garments / 100, '0.1')|Waterproof zip "
    "cost per garment and across the order.~Coated zips price by length, so centimetres times "
    "the rate is the per-garment trim cost buyers challenge first, across the order it states "
    "the purchase commitment.",
)

CLOTH_FINISHING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
