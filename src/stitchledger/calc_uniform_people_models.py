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


@C("jacket_length_cm torso_cm")
def equestrian_show_jacket(values: Values) -> CalcResult:
    """Show jacket length share of torso."""
    jacket = values.positive("jacket_length_cm")
    torso = values.positive("torso_cm")
    return "jacket_classic" if jacket >= torso else "jacket_short", {
        "jacket_share_pct": pct(jacket, torso)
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


@C("coat_fill_grams garment_area_m2")
def winter_coat_fill(values: Values) -> CalcResult:
    """Coat insulation fill weight per garment area."""
    fill = values.positive("coat_fill_grams")
    area = values.positive("garment_area_m2")
    density = fill / area
    return "fill_warm" if density >= 100 else "fill_light", {
        "grams_per_m2": v.quantize(density, "0.1")
    }


C.margins(
    "chef-hat-height|hat_height_cm required_height_cm|"
    "hat_standard|hat_short|margin_cm|0.1|"
    "Chef hat height against the house standard.",
    "chef-apron-coverage|apron_length_cm knee_height_cm|"
    "apron_covers|apron_short|margin_cm|0.1|"
    "Apron length against knee height for splash coverage.",
    "school-skirt-length|skirt_length_cm knee_height_cm|"
    "skirt_compliant|skirt_short|margin_cm|0.1|"
    "Skirt length against the school knee rule.",
    "equestrian-boot-height|boot_height_cm calf_cm|"
    "boot_tall|boot_short|margin_cm|0.1|"
    "Riding boot height against calf measurement.",
    "equestrian-rein-grip|glove_grip_cn rein_tension_cn|"
    "rein_held|rein_slips|margin_cn|0.1|"
    "Glove grip force against rein tension.",
    "tennis-sweatband-capacity|sweatband_absorbency_ml sweat_ml|"
    "sweatband_holds|sweatband_saturated|margin_ml|0.1|"
    "Sweatband absorbency against match sweat volume.",
    "tennis-shoe-lateral|shoe_lateral_support_n required_n|"
    "lateral_held|lateral_rolls|margin_n|0.1|"
    "Court shoe lateral support against change-of-direction load.",
    "winter-hand-warmer|hand_warmer_hours required_hours|"
    "warmer_held|warmer_fades|margin_hours|0.1|"
    "Hand warmer duration against outing requirement.",
)


C.bps(
    "equestrian-seat-grip|seat_grip_bp:bp required_bp:bp|"
    "seat_secure|seat_slips|"
    "Full-seat grip share against the stability requirement.",
    "tennis-dress-stretch|dress_stretch_bp:bp required_bp:bp|"
    "stretch_held|stretch_restricts|"
    "Tennis dress stretch against serve movement requirement.",
    "winter-hat-coverage|hat_coverage_bp:bp required_bp:bp|"
    "ears_covered|ears_exposed|"
    "Hat ear coverage share against cold requirement.",
)


C.shares(
    "tennis-skirt-length|skirt_length_cm thigh_cm|"
    "0.8|skirt_match|skirt_short|skirt_share_pct|"
    "Tennis skirt length proportion of thigh.",
    "winter-coat-length|coat_length_cm torso_cm|"
    "1.5|coat_long|coat_short|coat_share_pct|"
    "Winter coat length share of torso for coverage class.",
)


UNIFORM_PEOPLE_CALCS: tuple[Calc, ...] = C.calcs
