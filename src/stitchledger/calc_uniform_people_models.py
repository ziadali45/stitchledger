"""Uniform and occasion people arithmetic split from people models."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped, pct

C = grouped("production")


@C("wash_temp_c required_temp_c cycles:i")
def scrubs_hygiene_wash(values: Values) -> CalcResult:
    """Healthcare laundry temperature against the hygiene requirement."""
    temp = values.decimal("wash_temp_c")
    required = values.positive("required_temp_c")
    cycles = values.positive_int("cycles")
    return "hygiene_held" if temp >= required else "hygiene_short", {
        "margin_c": v.quantize(temp - required, "0.1"),
        "cycles": cycles,
    }


@C("fluid_ml strike_through_ml")
def scrubs_fluid_resistance(values: Values) -> CalcResult:
    """Fluid strike-through against the applied challenge volume."""
    fluid = values.positive("fluid_ml")
    through = values.decimal("strike_through_ml")
    return "fluid_blocked" if through == 0 else "fluid_penetrates", {
        "penetration_pct": pct(through, fluid)
    }


@C("pocket_count:i required_pockets:i")
def scrubs_pocket_provision(values: Values) -> CalcResult:
    """Pocket provision against the clinical role requirement."""
    pockets = values.nonnegative_int("pocket_count")
    required = values.positive_int("required_pockets")
    return "pockets_covered" if pockets >= required else "pockets_short", {
        "margin": pockets - required
    }


@C("colour_code:t departments:t")
def scrubs_colour_coding(values: Values) -> CalcResult:
    """Department colour code present in the stated coding list."""
    code = str(values["colour_code"])
    departments = str(values["departments"])
    coded = [part.strip() for part in departments.split(",") if part.strip()]
    return "colour_coded" if code in coded else "colour_uncoded", {"departments_coded": len(coded)}


@C("hat_height_cm required_height_cm")
def chef_hat_height(values: Values) -> CalcResult:
    """Chef hat height against the house standard."""
    height = values.positive("hat_height_cm")
    required = values.positive("required_height_cm")
    return "hat_standard" if height >= required else "hat_short", {
        "margin_cm": v.quantize(height - required, "0.1")
    }


@C("apron_length_cm knee_height_cm")
def chef_apron_coverage(values: Values) -> CalcResult:
    """Apron length against knee height for splash coverage."""
    apron = values.positive("apron_length_cm")
    knee = values.positive("knee_height_cm")
    return "apron_covers" if apron >= knee else "apron_short", {
        "margin_cm": v.quantize(apron - knee, "0.1")
    }


@C("jacket_layers:i kitchen_temp_c")
def chef_jacket_ventilation(values: Values) -> CalcResult:
    """Jacket layering against kitchen working temperature."""
    layers = values.positive_int("jacket_layers")
    temp = values.decimal("kitchen_temp_c")
    return "ventilation_needed" if temp >= 30 and layers > 1 else "ventilation_ok", {
        "layers": layers,
        "kitchen_temp_c": v.quantize(temp, "0.1"),
    }


@C("shoe_grip_coefficient required_coefficient")
def kitchen_shoe_grip(values: Values) -> CalcResult:
    """Kitchen shoe grip coefficient against the slip requirement."""
    grip = values.decimal("shoe_grip_coefficient")
    required = values.positive("required_coefficient")
    return "grip_held" if grip >= required else "grip_slips", {
        "margin": v.quantize(grip - required, "0.001")
    }


@C("pupils:i blazer_share_bp:bp")
def school_blazer_demand(values: Values) -> CalcResult:
    """Blazer demand from pupil count and blazer-wearing share."""
    pupils = values.positive_int("pupils")
    share = values.integer("blazer_share_bp")
    blazers = ceil(Decimal(pupils) * share / 10000)
    return "blazer_bulk" if blazers > 500 else "blazer_standard", {"blazers": blazers}


@C("tie_length_cm pupil_height_cm")
def school_tie_length(values: Values) -> CalcResult:
    """Tie length proportion of pupil height."""
    tie = values.positive("tie_length_cm")
    height = values.positive("pupil_height_cm")
    return "tie_proportioned" if tie <= height / 3 else "tie_long", {
        "tie_share_pct": pct(tie, height)
    }


@C("skirt_length_cm knee_height_cm")
def school_skirt_length(values: Values) -> CalcResult:
    """Skirt length against the school knee rule."""
    skirt = values.positive("skirt_length_cm")
    knee = values.positive("knee_height_cm")
    return "skirt_compliant" if skirt >= knee else "skirt_short", {
        "margin_cm": v.quantize(skirt - knee, "0.1")
    }


@C("growth_cm term_months:i")
def school_growth_allowance(values: Values) -> CalcResult:
    """Growth allowance per term month for uniform sizing."""
    growth = values.decimal("growth_cm")
    months = values.positive_int("term_months")
    return "growth_fast" if growth / months >= 1 else "growth_steady", {
        "cm_per_month": v.quantize(growth / months, "0.01")
    }


@C("pe_kit_sets:i pupils:i wash_days:i")
def school_pe_kit_rotation(values: Values) -> CalcResult:
    """PE kit sets per pupil against the wash rotation."""
    sets = values.positive_int("pe_kit_sets")
    pupils = values.positive_int("pupils")
    wash = values.positive_int("wash_days")
    return "rotation_covered" if sets >= pupils * 2 else "rotation_tight", {
        "sets_per_pupil": v.quantize(Decimal(sets) / pupils, "0.01"),
        "wash_days": wash,
    }


@C("shoe_size_step sizes:i pupils:i")
def school_shoe_size_curve(values: Values) -> CalcResult:
    """Shoe size range and average pupils per size."""
    step = values.positive("shoe_size_step")
    sizes = values.positive_int("sizes")
    pupils = values.positive_int("pupils")
    return "curve_wide" if sizes >= 8 else "curve_standard", {
        "range_sizes": v.quantize(step * (sizes - 1), "0.1"),
        "pupils_per_size": v.quantize(Decimal(pupils) / sizes, "0.1"),
    }


@C("lost_items:i pupils:i term_weeks:i")
def school_lost_property(values: Values) -> CalcResult:
    """Lost uniform items per pupil per term week."""
    lost = values.nonnegative_int("lost_items")
    pupils = values.positive_int("pupils")
    weeks = values.positive_int("term_weeks")
    rate = Decimal(lost) / (pupils * weeks)
    return "loss_high" if rate > Decimal("0.05") else "loss_standard", {
        "items_per_pupil_week": v.quantize(rate, "0.001")
    }


@C("grant_cents:m uniform_cost:m pupils:i")
def school_uniform_grant(values: Values) -> CalcResult:
    """Uniform grant coverage of the full uniform cost."""
    grant = values.integer("grant_cents")
    cost = values.integer("uniform_cost")
    pupils = values.positive_int("pupils")
    return "grant_covers" if grant >= cost else "grant_partial", {
        "shortfall_per_pupil_cents": cost - grant,
        "total_shortfall_cents": (cost - grant) * pupils,
    }


@C("knee_patch_cm thigh_cm")
def equestrian_knee_patch(values: Values) -> CalcResult:
    """Knee patch coverage of the thigh for saddle grip."""
    patch = values.positive("knee_patch_cm")
    thigh = values.positive("thigh_cm")
    return "patch_full" if patch >= thigh / 2 else "patch_partial", {
        "patch_share_pct": pct(patch, thigh)
    }


@C("seat_grip_bp:bp required_bp:bp")
def equestrian_seat_grip(values: Values) -> CalcResult:
    """Full-seat grip share against the stability requirement."""
    grip = values.integer("seat_grip_bp")
    required = values.integer("required_bp")
    return "seat_secure" if grip >= required else "seat_slips", {"margin_bp": grip - required}


@C("boot_height_cm calf_cm")
def equestrian_boot_height(values: Values) -> CalcResult:
    """Riding boot height against calf measurement."""
    boot = values.positive("boot_height_cm")
    calf = values.positive("calf_cm")
    return "boot_tall" if boot >= calf else "boot_short", {
        "margin_cm": v.quantize(boot - calf, "0.1")
    }


@C("jacket_length_cm torso_cm")
def equestrian_show_jacket(values: Values) -> CalcResult:
    """Show jacket length share of torso."""
    jacket = values.positive("jacket_length_cm")
    torso = values.positive("torso_cm")
    return "jacket_classic" if jacket >= torso else "jacket_short", {
        "jacket_share_pct": pct(jacket, torso)
    }


@C("glove_grip_cn rein_tension_cn")
def equestrian_rein_grip(values: Values) -> CalcResult:
    """Glove grip force against rein tension."""
    grip = values.positive("glove_grip_cn")
    tension = values.positive("rein_tension_cn")
    return "rein_held" if grip >= tension else "rein_slips", {
        "margin_cn": v.quantize(grip - tension, "0.1")
    }


@C("helmet_circumference_cm head_circumference_cm")
def equestrian_helmet_fit(values: Values) -> CalcResult:
    """Riding helmet circumference ease over the head."""
    helmet = values.positive("helmet_circumference_cm")
    head = values.positive("head_circumference_cm")
    ease = helmet - head
    return "helmet_fits" if Decimal(0) <= ease <= 2 else "helmet_off", {
        "ease_cm": v.quantize(ease, "0.1")
    }


@C("breeches_waist_cm waist_cm rise_cm")
def equestrian_breeches_rise(values: Values) -> CalcResult:
    """Breeches waist ease and rise class."""
    breeches = values.positive("breeches_waist_cm")
    waist = values.positive("waist_cm")
    rise = values.positive("rise_cm")
    return "rise_high" if rise >= 28 else "rise_mid", {
        "waist_ease_cm": v.quantize(breeches - waist, "0.1")
    }


@C("stock_tie_length_cm neck_cm")
def equestrian_stock_tie(values: Values) -> CalcResult:
    """Stock tie length against neck circumference wraps."""
    tie = values.positive("stock_tie_length_cm")
    neck = values.positive("neck_cm")
    return "stock_wraps" if tie >= neck * 2 else "stock_short", {
        "wraps": v.quantize(tie / neck, "0.01")
    }


@C("skirt_length_cm thigh_cm")
def tennis_skirt_length(values: Values) -> CalcResult:
    """Tennis skirt length proportion of thigh."""
    skirt = values.positive("skirt_length_cm")
    thigh = values.positive("thigh_cm")
    return "skirt_match" if skirt >= thigh * Decimal("0.8") else "skirt_short", {
        "skirt_share_pct": pct(skirt, thigh)
    }


@C("ball_pocket_count:i balls:i")
def tennis_ball_pocket(values: Values) -> CalcResult:
    """Ball pocket provision against balls carried."""
    pockets = values.positive_int("ball_pocket_count")
    balls = values.positive_int("balls")
    return "balls_carried" if pockets >= balls else "balls_short", {"margin": pockets - balls}


@C("visor_brim_cm face_width_cm")
def tennis_visor_shade(values: Values) -> CalcResult:
    """Visor brim shade proportion of face width."""
    brim = values.positive("visor_brim_cm")
    face = values.positive("face_width_cm")
    return "visor_shades" if brim >= face / 2 else "visor_narrow", {
        "brim_ratio": v.quantize(brim / face, "0.001")
    }


@C("sweatband_absorbency_ml sweat_ml")
def tennis_sweatband_capacity(values: Values) -> CalcResult:
    """Sweatband absorbency against match sweat volume."""
    absorbency = values.positive("sweatband_absorbency_ml")
    sweat = values.positive("sweat_ml")
    return "sweatband_holds" if absorbency >= sweat else "sweatband_saturated", {
        "margin_ml": v.quantize(absorbency - sweat, "0.1")
    }


@C("shoe_lateral_support_n required_n")
def tennis_shoe_lateral(values: Values) -> CalcResult:
    """Court shoe lateral support against change-of-direction load."""
    support = values.positive("shoe_lateral_support_n")
    required = values.positive("required_n")
    return "lateral_held" if support >= required else "lateral_rolls", {
        "margin_n": v.quantize(support - required, "0.1")
    }


@C("dress_stretch_bp:bp required_bp:bp")
def tennis_dress_stretch(values: Values) -> CalcResult:
    """Tennis dress stretch against serve movement requirement."""
    stretch = values.integer("dress_stretch_bp")
    required = values.integer("required_bp")
    return "stretch_held" if stretch >= required else "stretch_restricts", {
        "margin_bp": stretch - required
    }


@C("shorts_inseam_cm thigh_cm")
def tennis_shorts_inseam(values: Values) -> CalcResult:
    """Tennis shorts inseam proportion of thigh."""
    inseam = values.positive("shorts_inseam_cm")
    thigh = values.positive("thigh_cm")
    return "inseam_match" if inseam >= thigh / 2 else "inseam_short", {
        "inseam_share_pct": pct(inseam, thigh)
    }


@C("warmup_minutes:i match_minutes:i")
def tennis_warmup_ratio(values: Values) -> CalcResult:
    """Warm-up minutes as a share of match duration."""
    warmup = values.positive_int("warmup_minutes")
    match = values.positive_int("match_minutes")
    return "warmup_ample" if warmup >= 15 else "warmup_brief", {
        "warmup_share_pct": pct(Decimal(warmup), Decimal(match))
    }


@C("coat_length_cm torso_cm")
def winter_coat_length(values: Values) -> CalcResult:
    """Winter coat length share of torso for coverage class."""
    coat = values.positive("coat_length_cm")
    torso = values.positive("torso_cm")
    return "coat_long" if coat >= torso * Decimal("1.5") else "coat_short", {
        "coat_share_pct": pct(coat, torso)
    }


@C("glove_insulation_gsm:i temperature_c:s")
def winter_glove_insulation(values: Values) -> CalcResult:
    """Glove insulation weight against temperature class."""
    gsm = values.positive_int("glove_insulation_gsm")
    temp = values.decimal("temperature_c")
    return "gloves_warm" if gsm >= 100 or temp >= 0 else "gloves_cold", {
        "gsm": gsm,
        "temperature_c": v.quantize(temp, "0.1"),
    }


@C("scarf_length_cm neck_cm wraps:i")
def winter_scarf_wraps(values: Values) -> CalcResult:
    """Scarf tails after neck wraps in winter styling."""
    scarf = values.positive("scarf_length_cm")
    neck = values.positive("neck_cm")
    wraps = values.positive_int("wraps")
    tail = (scarf - neck * wraps) / 2
    return "scarf_tails_long" if tail >= 25 else "scarf_tails_short", {
        "tail_cm": v.quantize(tail, "0.1")
    }


@C("boot_insulation_gsm:i temperature_c:s")
def winter_boot_insulation(values: Values) -> CalcResult:
    """Boot insulation weight against temperature class."""
    gsm = values.positive_int("boot_insulation_gsm")
    temp = values.decimal("temperature_c")
    return "boots_warm" if gsm >= 200 or temp >= 0 else "boots_cold", {"gsm": gsm}


@C("hat_coverage_bp:bp required_bp:bp")
def winter_hat_coverage(values: Values) -> CalcResult:
    """Hat ear coverage share against cold requirement."""
    coverage = values.integer("hat_coverage_bp")
    required = values.integer("required_bp")
    return "ears_covered" if coverage >= required else "ears_exposed", {
        "margin_bp": coverage - required
    }


@C("thermal_layers:i temperature_c:s")
def winter_layer_count(values: Values) -> CalcResult:
    """Thermal layer count against temperature class."""
    layers = values.positive_int("thermal_layers")
    temp = values.decimal("temperature_c")
    needed = 3 if temp < -10 else 2 if temp < 0 else 1
    return "layers_held" if layers >= needed else "layers_short", {
        "needed_layers": needed,
        "margin": layers - needed,
    }


@C("hand_warmer_hours required_hours")
def winter_hand_warmer(values: Values) -> CalcResult:
    """Hand warmer duration against outing requirement."""
    hours = values.positive("hand_warmer_hours")
    required = values.positive("required_hours")
    return "warmer_held" if hours >= required else "warmer_fades", {
        "margin_hours": v.quantize(hours - required, "0.1")
    }


@C("coat_fill_grams garment_area_m2")
def winter_coat_fill(values: Values) -> CalcResult:
    """Coat insulation fill weight per garment area."""
    fill = values.positive("coat_fill_grams")
    area = values.positive("garment_area_m2")
    density = fill / area
    return "fill_warm" if density >= 100 else "fill_light", {
        "grams_per_m2": v.quantize(density, "0.1")
    }


UNIFORM_PEOPLE_CALCS: tuple[Calc, ...] = C.calcs
