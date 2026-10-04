"""Material arithmetic: roll splicing, shade lots, packs and wash recipes.

Fabric and trim are bought in rolls, lots and packs while orders
consume metres and pieces; the mismatch is where material money
leaks. These calculators price the mismatch explicitly instead of
burying it in a waste percentage nobody can audit.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_expr import ceil, paired_lengths, pct
from stitchledger.engine import CalcResult, Values, calcs_from, model_rows
from stitchledger.engine import production as C


@C("roll_lengths_m:t lay_length_m splice_loss_m=0.3")
def roll_splice_plan(values: Values) -> CalcResult:
    """Rolls consumed in stated order to build one lay, splice loss charged.

    Rolls are spliced in the order listed because shade sequence is
    fixed on the table; each join consumes the stated splice loss.
    The remnant after the lay is named so it can be booked back to
    stock instead of disappearing into cutting waste.
    """
    roll_lengths = values.positive_list("roll_lengths_m")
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
    lot_metres = values.positive_list("lot_metres")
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


_MATERIAL_ROWS_1 = model_rows(
    "production",
    "embroidery-stitch-costing|stitches_per_garment:i heads:i rpm garments:i "
    "efficiency_bp:bp thread_m_per_1000_stitches thread_price_cents_per_km "
    "machine_rate_cents_per_hour:i|stitches:positive_int,heads:positive_int,"
    "rpm:positive,embroidery_stitch_garments:positive_int,efficiency:bp_frac,"
    "thread_m_per_1000_stitches:decimal,thread_price_cents_per_km:decimal,"
    "machine_rate_cents_per_hour:positive_int|!2:out_of_range:efficiency must be "
    "positive::efficiency <= 0;batches=ceil(Decimal(embroidery_stitch_garments) / "
    "heads);minutes_per_batch=Decimal(stitches) / (rpm * efficiency);"
    "machine_hours=Decimal(batches) * minutes_per_batch / 60;"
    "thread_metres=Decimal(stitches * embroidery_stitch_garments) * "
    "thread_m_per_1000_stitches / 1000;thread_cost=thread_metres / 1000 * "
    "thread_price_cents_per_km;machine_cost=machine_hours * "
    "machine_rate_cents_per_hour;total_cost=thread_cost + machine_cost|"
    "='embroidery_costed'|batches;minutes_per_batch~;machine_hours~0.0001;"
    "thread_metres~;thread_cost_cents=ceil(thread_cost);"
    "machine_cost_cents=ceil(machine_cost);total_cost_cents=ceil(total_cost);"
    "cost_per_garment_cents~0.0001=total_cost / embroidery_stitch_garments|Embroidery "
    "time and thread cost from stitch count and head count.",
    "dye-bath-exhaustion|initial_conc_g_per_litre final_conc_g_per_litre liquor_litres "
    "fabric_kg salt_g_per_litre=0|initial:positive,final:decimal,liquor:positive,"
    "fabric:positive,salt_g_per_litre:decimal|!2:out_of_range:final concentration "
    "cannot exceed initial::final > initial;exhausted_g=(initial - final) * liquor;"
    "exhaustion=(initial - final) / initial|exhaustion_good exhaustion_poor exhaustion "
    ">= Decimal('0.8')|exhaustion_pct=pct(initial - final, initial);"
    "dye_uptake_g_per_kg~0.0001=exhausted_g / fabric;residual_dye_kg~0.0001=final * "
    "liquor / 1000;liquor_ratio_litres_per_kg~0.0001=liquor / fabric;"
    "salt_kg~0.0001=salt_g_per_litre * liquor / 1000|Dye exhaustion, uptake and "
    "residual dye left in the bath.",
    "interlining-fusing-yield|required_area_m2 roll_width_m roll_length_m "
    "shrinkage_bp:bp=0 defect_bp:bp=0 pieces:i|required:positive:required_area_m2,"
    "shrinkage:bp_frac:shrinkage_bp,defect:bp_frac:defect_bp,"
    "interlining_fusing_pieces:positive_int:pieces,roll_width_m:positive:roll_width_m,"
    "roll_length_m:positive:roll_length_m|roll_area=roll_width_m * roll_length_m;"
    "!2:out_of_range:shrinkage and defect must be below 10000::shrinkage >= 1 or "
    "defect >= 1;gross_required=required / ((1 - shrinkage) * (1 - defect));"
    "rolls=ceil(gross_required / roll_area);purchased=Decimal(rolls) * roll_area|"
    "='rolls_planned'|net_area_m2~0.0001=required;"
    "gross_required_m2~0.0001=gross_required;roll_area_m2~0.0001=roll_area;rolls;"
    "purchased_area_m2~0.0001=purchased;surplus_area_m2~0.0001=purchased - "
    "gross_required;area_utilisation_pct=pct(gross_required, purchased);"
    "net_area_per_piece_m2~0.0001=required / interlining_fusing_pieces|Interlining "
    "rolls to buy after shrinkage and defect allowances.",
    "trim-pack-rounding|required_units:i pack_size:i pack_price_cents:i waste_bp:bp=0|"
    "required:positive_int,pack_size:positive_int,pack_price:positive_int,"
    "waste:bp_frac|adjusted=Decimal(required) * (1 + waste);packs=ceil(adjusted / "
    "pack_size);purchased=packs * pack_size;total_cost=packs * pack_price|"
    "pack_surplus_high pack_tight purchased > required * Decimal('1.1')|"
    "required_units=required;waste_allowance_units=ceil(adjusted) - required;"
    "adjusted_units=ceil(adjusted);packs;purchased_units=purchased;"
    "surplus_units=purchased - required;total_cost_cents=total_cost;"
    "effective_cost_per_required_cents~0.0001=Decimal(total_cost) / required|Trim "
    "packs to buy once waste allowance and pack rounding apply.~Buttons and labels "
    "arrive in fixed packs, the waste allowance inflates the requirement first, then "
    "rounding to whole packs adds a second surplus. Both surpluses are priced so a "
    "buyer can see what pack-size negotiation is worth.",
    "swim-elastic-recovery|stretched_length_cm recovered_length_cm original_length_cm|"
    "stretched:decimal,recovered:decimal,original:decimal|growth=recovered - original|"
    "elastic_recovered elastic_grown growth <= original * Decimal('0.02')|"
    "growth_cm~0.01=growth;growth_pct=pct(growth, original);recovery_pct=pct(stretched "
    "- recovered, stretched - original) if stretched > original else Decimal(0)|"
    "Elastic growth and recovery after stretch, against the original length..",
    "swim-chlorine-resistance|strength_before_n strength_after_n exposure_hours|"
    "before:decimal,after:decimal,hours:decimal|retained=pct(after, before)|"
    "chlorine_resistant chlorine_degraded retained >= 80|retained_pct=retained;"
    "loss_per_hour_pct~0.0001=(Decimal(100) - retained) / hours|Strength retained "
    "after chlorinated-water exposure, per hour of loss..",
    "swim-upf-rating|uv_transmittance_bp:bp transmittance_variance_bp:bp=0|"
    "transmittance:integer,variance:integer|effective=transmittance + variance;"
    "upf=Decimal(10000) / effective if effective else Decimal(999)|upf_excellent "
    "upf_limited upf >= 50|effective_transmittance_bp=effective;upf~0.1=min(upf, "
    "Decimal(999))|Ultraviolet protection factor from measured transmittance plus "
    "variance..",
    "swim-lining-consumption|shell_area_m2 lining_share_bp:bp garments:i waste_bp:bp=0|"
    "shell:decimal,share:integer,garments:positive_int,waste:integer|net=shell * "
    "Decimal(share) / 10000;gross=net * (1 + Decimal(waste) / 10000)|lining_full "
    "lining_partial share >= 9000|net_m2_per_garment~0.0001=net;"
    "gross_m2_per_garment~0.0001=gross;order_lining_m2~0.1=gross * garments|Lining "
    "area per garment and order from shell area and lined share..",
    "swim-cup-grading|base_cup_volume_ml grade_step_ml sizes:i|base:decimal,"
    "step:decimal,sizes:positive_int|largest=base + step * (sizes - 1)|cup_range_wide "
    "cup_range_standard largest >= base * 2|smallest_ml~0.1=base;"
    "largest_ml~0.1=largest;range_ml~0.1=largest - base|Cup volume range across the "
    "graded size set from base and step..",
    "swim-strap-load|body_mass_kg straps:i safety_factor|mass:decimal,"
    "straps:positive_int,factor:decimal|load_n=mass * Decimal('9.81') / straps|"
    "strap_heavy_load strap_standard load_n > 150|load_per_strap_n~0.1=load_n;"
    "required_strength_n~0.1=load_n * factor|Load per strap and required strength at "
    "the stated safety factor..",
    "swim-print-placement|panel_width_cm motif_width_cm repeats:i|panel:decimal,"
    "motif:decimal,repeats:positive_int|used=motif * repeats|print_fits "
    "print_overflows used <= panel|used_width_cm~0.1=used;margin_cm~0.1=panel - used;"
    "coverage_pct=pct(used, panel)|Motif repeats against panel width: coverage, margin "
    "and fit..",
    "swim-saltwater-fade|colour_change_grade exposure_cycles:i required_grade|"
    "grade:decimal,cycles:positive_int,required:decimal|-|fade_held fade_failed grade "
    ">= required|grade_margin~0.01=grade - required;cycles_tested=cycles|Colour-change "
    "grade margin after saltwater exposure cycles..",
    "fabric-gsm-variance-cost|target_gsm actual_gsm area_m2 price_cents_per_kg:i "
    "garments:i|target:positive,actual:positive,area:positive,price:positive_int+dec,"
    "fabric_gsm_garments:positive_int|target_kg=target * area / 1000;actual_kg=actual "
    "* area / 1000;variance_kg=actual_kg - target_kg;variance_cost=variance_kg * price;"
    "variance_pct=(actual - target) * 100 / target|='gsm_heavy' if variance_pct > 3 "
    "else 'gsm_light' if variance_pct < -3 else 'gsm_within_tolerance'|"
    "target_kg~0.0001;actual_kg~0.0001;variance_kg~0.0001;variance_pct~;"
    "variance_cost_cents=ceil(variance_cost);"
    "cost_per_garment_cents~0.0001=variance_cost / fabric_gsm_garments|Cost of fabric "
    "delivered heavier or lighter than specified GSM.~Fabric bought by weight but "
    "consumed by area: every gram per square metre above target is paid for and sewn "
    "into garments that were costed lighter. Variance is signed, so underweight fabric "
    "reports a saving beside its quality risk.",
)

MATERIAL_MODEL_CALCS = calcs_from(__name__) + _MATERIAL_ROWS_1
