"""Dyehouse arithmetic: water, effluent, colour match and dosing.

Wet processing spends water, chemicals and re-dyes. These
calculators state litres per kilogram, effluent load, colour
difference against tolerance, lab-dip approval, right-first-time
rate and dosing accuracy so the dyehouse is managed on numbers.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("production")


@C("water_litres fabric_kg batches:i")
def dyehouse_water_per_kg(values: Values) -> CalcResult:
    """Process water per kilogram of fabric over stated batches.

    Litres per kilogram is the dyehouse efficiency figure buyers
    audit; per batch it states what one machine load drinks
    before rinsing discipline is even discussed.
    """
    water_litres = values.positive("water_litres")
    fabric_kg = values.positive("fabric_kg")
    batch_count = values.positive_int("batches")
    per_kg = water_litres / fabric_kg
    return "water_heavy" if per_kg > 80 else "water_standard", {
        "litres_per_kg": v.quantize(per_kg),
        "litres_per_batch": v.quantize(water_litres / batch_count),
        "kg_per_batch": v.quantize(fabric_kg / batch_count),
    }


@C("effluent_litres cod_mg_litre fabric_kg")
def dyehouse_effluent_load(values: Values) -> CalcResult:
    """Effluent COD load in kilograms and per kilogram of fabric.

    Concentration times volume is the load the treatment plant
    must remove; per kilogram of fabric it compares recipes and
    machines on environmental cost, not just shade.
    """
    effluent_litres = values.positive("effluent_litres")
    cod_mg = values.positive("cod_mg_litre")
    fabric_kg = values.positive("fabric_kg")
    cod_kg = effluent_litres * cod_mg / 1_000_000
    return "effluent_heavy" if cod_kg / fabric_kg > Decimal("0.05") else "effluent_standard", {
        "cod_kg": v.quantize(cod_kg, "0.0001"),
        "cod_g_per_kg_fabric": v.quantize(cod_kg * 1000 / fabric_kg),
        "effluent_litres_per_kg": v.quantize(effluent_litres / fabric_kg),
    }


@C("delta_l delta_a delta_b tolerance")
def colour_match_delta_e(values: Values) -> CalcResult:
    """Colour difference from Lab deltas against buyer tolerance.

    Delta E is the root-sum-square of lightness and chromatic
    differences; against tolerance it states pass or re-dye
    without an argument under the light box.
    """
    delta_l = values.decimal("delta_l")
    delta_a = values.decimal("delta_a")
    delta_b = values.decimal("delta_b")
    tolerance = values.positive("tolerance")
    delta_e = (delta_l * delta_l + delta_a * delta_a + delta_b * delta_b).sqrt()
    return "shade_off" if delta_e > tolerance else "shade_matched", {
        "delta_e": v.quantize(delta_e, "0.0001"),
        "tolerance": v.quantize(tolerance, "0.0001"),
        "margin": v.quantize(tolerance - delta_e, "0.0001"),
    }


@C("dips:i approved:i rounds:i")
def lab_dip_approval_rate(values: Values) -> CalcResult:
    """Lab-dip approval share and dips per approval round.

    Approval rate over stated rounds states how many dips the
    colour team burns per shade; a low rate is a recipe or
    communication problem measured in days of lead time.
    """
    dip_count = values.positive_int("dips")
    approved_count = values.positive_int("approved")
    round_count = values.positive_int("rounds")
    if approved_count > dip_count:
        raise out_of_range("approved cannot exceed dips", field="approved")
    approval_share = Decimal(approved_count) / dip_count
    return "approval_slow" if approval_share < Decimal("0.3") else "approval_held", {
        "approval_pct": v.quantize(approval_share * 100),
        "dips_per_round": v.quantize(Decimal(dip_count) / round_count),
        "dips_per_approval": v.quantize(Decimal(dip_count) / approved_count),
    }


@C("batches:i right_first_time:i redye_cost:m")
def dye_batch_right_first_time(values: Values) -> CalcResult:
    """Right-first-time dyeing rate and expected re-dye cost.

    Batches that pass shade first time save a full re-dye cycle;
    the rate with re-dye cost per batch states what shade
    discipline is worth in money and machine hours.
    """
    batch_count = values.positive_int("batches")
    right_count = values.positive_int("right_first_time")
    redye_cents = values.positive_int("redye_cost")
    if right_count > batch_count:
        raise out_of_range("right_first_time cannot exceed batches", field="right_first_time")
    right_share = Decimal(right_count) / batch_count
    failed = batch_count - right_count
    return "rft_low" if right_share < Decimal("0.85") else "rft_held", {
        "rft_pct": v.quantize(right_share * 100),
        "failed_batches": failed,
        "redye_cost_cents": failed * redye_cents,
    }


@C("target_g actual_g tolerance_bp:bp")
def chemical_dosing_accuracy(values: Values) -> CalcResult:
    """Chemical dosing error against target and tolerance share.

    Dosing error in grams and percent states whether the
    dispensing system holds recipe tolerance; shade variation
    traced to dosing is preventable variation.
    """
    target_g = values.positive("target_g")
    actual_g = values.positive("actual_g")
    tolerance_share = values.bp_frac("tolerance_bp")
    error_g = actual_g - target_g
    error_share = abs(error_g) / target_g
    return "dosing_off" if error_share > tolerance_share else "dosing_held", {
        "error_g": v.quantize(error_g),
        "error_pct": v.quantize(error_share * 100),
        "tolerance_g": v.quantize(target_g * tolerance_share),
    }


@C("fabric_kg liquor_ratio dye_pct_bp:bp")
def dye_recipe_bath_plan(values: Values) -> CalcResult:
    """Dye bath volume and dye mass from liquor ratio and shade depth.

    Liquor ratio times fabric mass is bath volume; dye percent on
    weight of fabric is dye mass. Both together are the recipe
    scaled to the machine load without a spreadsheet.
    """
    fabric_kg = values.positive("fabric_kg")
    liquor_ratio = values.positive("liquor_ratio")
    dye_share = values.bp_frac("dye_pct_bp")
    bath_litres = fabric_kg * liquor_ratio
    return "bath_large" if liquor_ratio > 10 else "bath_standard", {
        "bath_litres": v.quantize(bath_litres),
        "dye_kg": v.quantize(fabric_kg * dye_share, "0.0001"),
        "dye_g_per_litre": v.quantize(fabric_kg * dye_share * 1000 / bath_litres, "0.0001"),
    }


@C("steam_kg fabric_kg steam_cost_per_kg:m")
def dyehouse_steam_cost(values: Values) -> CalcResult:
    """Steam consumption and cost per kilogram of dyed fabric.

    Heating liquor is the dyehouse energy bill; steam per
    kilogram and its cost compare machines and heat recovery
    on the figure that reaches the garment cost.
    """
    steam_kg = values.positive("steam_kg")
    fabric_kg = values.positive("fabric_kg")
    steam_rate = values.positive_int("steam_cost_per_kg")
    total_cents = ceil(steam_kg * steam_rate)
    return "steam_heavy" if steam_kg / fabric_kg > 3 else "steam_standard", {
        "steam_per_kg_fabric": v.quantize(steam_kg / fabric_kg),
        "total_cents": total_cents,
        "cents_per_kg_fabric": v.quantize(Decimal(total_cents) / fabric_kg),
    }


@C("shade_depth_bp:bp wash_cycles:i fastness_grade")
def shade_fastness_risk(values: Values) -> CalcResult:
    """Shade depth and wash exposure against held fastness grade.

    Deep shades washed often are where fastness fails first;
    exposure index against grade states which orders need the
    extra fixation step before bulk dyeing commits.
    """
    depth_share = values.bp_frac("shade_depth_bp")
    wash_count = values.positive_int("wash_cycles")
    grade = values.positive("fastness_grade")
    exposure = depth_share * wash_count
    return "fastness_at_risk" if exposure > Decimal("0.5") and grade < 4 else "fastness_held", {
        "exposure_index": v.quantize(exposure, "0.0001"),
        "fastness_grade": v.quantize(grade),
        "wash_cycles": wash_count,
    }


@C("machine_capacity_kg load_kg cycle_hours")
def dye_machine_utilisation(values: Values) -> CalcResult:
    """Dye machine load share and batches per day at cycle time.

    Load against capacity is utilisation; cycle hours cap
    batches per day. Together they state whether the dyehouse
    bottleneck is machine size or cycle discipline.
    """
    capacity_kg = values.positive("machine_capacity_kg")
    load_kg = values.positive("load_kg")
    cycle_hours = values.positive("cycle_hours")
    if load_kg > capacity_kg:
        raise out_of_range("load_kg cannot exceed machine_capacity_kg", field="load_kg")
    load_share = load_kg / capacity_kg
    return "machine_underloaded" if load_share < Decimal("0.7") else "machine_loaded", {
        "load_pct": v.quantize(load_share * 100),
        "batches_per_day": v.quantize(Decimal(24) / cycle_hours),
        "kg_per_day": v.quantize(load_kg * 24 / cycle_hours),
    }


@C("chemical_kg price_per_kg:m fabric_kg")
def chemical_cost_per_kg(values: Values) -> CalcResult:
    """Chemical cost per kilogram of fabric at stated consumption.

    Auxiliaries and dyes priced per kilogram of fabric are the
    wet-processing cost line; against fabric value it states
    whether chemistry or cloth drives the garment cost.
    """
    chemical_kg = values.positive("chemical_kg")
    price_cents = values.positive_int("price_per_kg")
    fabric_kg = values.positive("fabric_kg")
    total_cents = ceil(chemical_kg * price_cents)
    return "chemical_dear" if total_cents / fabric_kg > 100 else "chemical_standard", {
        "total_cents": total_cents,
        "cents_per_kg_fabric": v.quantize(Decimal(total_cents) / fabric_kg),
        "chemical_g_per_kg_fabric": v.quantize(chemical_kg * 1000 / fabric_kg),
    }


@C("rinse_litres fabric_kg rinse_stages:i")
def rinse_water_plan(values: Values) -> CalcResult:
    """Rinse water per kilogram and per stage after dyeing.

    Rinsing is half the dyehouse water bill; litres per
    kilogram split by stage states where counter-flow rinsing
    would save before new machines are bought.
    """
    rinse_litres = values.positive("rinse_litres")
    fabric_kg = values.positive("fabric_kg")
    stage_count = values.positive_int("rinse_stages")
    per_kg = rinse_litres / fabric_kg
    return "rinse_heavy" if per_kg > 40 else "rinse_standard", {
        "litres_per_kg": v.quantize(per_kg),
        "litres_per_stage": v.quantize(rinse_litres / stage_count),
        "litres_per_kg_stage": v.quantize(per_kg / stage_count),
    }


DYEHOUSE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
