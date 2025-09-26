"""Thermal and sailing material arithmetic split from material models."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct

C = grouped("production")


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


@C("sock_cuff_cm ankle_cm")
def sock_cuff_grip(values: Values) -> CalcResult:
    """Sock cuff circumference against ankle for stay-up grip."""
    cuff = values.positive("sock_cuff_cm")
    ankle = values.positive("ankle_cm")
    return "sock_stays" if cuff <= ankle else "sock_slips", {
        "margin_cm": v.quantize(ankle - cuff, "0.1")
    }


@C("vest_pockets:i tackle_items:i")
def fishing_vest_pockets(values: Values) -> CalcResult:
    """Fishing vest pocket provision against tackle items."""
    pockets = values.positive_int("vest_pockets")
    items = values.positive_int("tackle_items")
    return "pockets_ample" if pockets >= items else "pockets_short", {
        "items_per_pocket": v.quantize(Decimal(items) / pockets, "0.01")
    }


@C("boot_sole_lugs:i lug_depth_mm")
def fishing_wading_grip(values: Values) -> CalcResult:
    """Wading boot lug count and depth for river grip."""
    lugs = values.positive_int("boot_sole_lugs")
    depth = values.positive("lug_depth_mm")
    return "grip_held" if lugs >= 20 and depth >= 5 else "grip_slips", {
        "total_lug_mm": v.quantize(depth * lugs, "0.1")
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


@C("harness_waist_cm waist_cm")
def climbing_harness_fit(values: Values) -> CalcResult:
    """Harness waist belt ease over waist measurement."""
    harness = values.positive("harness_waist_cm")
    waist = values.positive("waist_cm")
    ease = harness - waist
    return "harness_fits" if Decimal(0) <= ease <= 10 else "harness_off", {
        "ease_cm": v.quantize(ease, "0.1")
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


@C("helmet_circumference_cm head_circumference_cm")
def climbing_helmet_fit(values: Values) -> CalcResult:
    """Climbing helmet circumference ease over the head."""
    helmet = values.positive("helmet_circumference_cm")
    head = values.positive("head_circumference_cm")
    ease = helmet - head
    return "helmet_fits" if Decimal(0) <= ease <= 3 else "helmet_off", {
        "ease_cm": v.quantize(ease, "0.1")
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


@C("thermal_layer_gsm:i sea_temp_c")
def sailing_thermal_layer(values: Values) -> CalcResult:
    """Thermal layer weight against sea temperature class."""
    gsm = values.positive_int("thermal_layer_gsm")
    temp = values.decimal("sea_temp_c")
    return "thermal_held" if gsm >= 200 or temp >= 18 else "thermal_cold", {"gsm": gsm}


C.margins(
    "thermal-cuff-length|cuff_length_cm wrist_cm|"
    "cuff_covers|cuff_short|margin_cm|0.1|"
    "Thumbhole cuff length beyond the wrist measurement.",
    "glove-length-fit|glove_length_cm hand_length_cm|"
    "glove_fits|glove_short|ease_cm|0.1|"
    "Glove length ease over hand length.",
    "fishing-fly-box-pocket|jacket_pocket_depth_cm fly_box_cm|"
    "box_fits|box_protrudes|margin_cm|0.1|"
    "Jacket pocket depth against fly box size.",
    "surfing-leash-length|leash_length_m board_length_m|"
    "leash_matched|leash_short|margin_m|0.01|"
    "Leash length against board length.",
    "sailing-lifejacket-buoyancy|lifejacket_buoyancy_n required_n|"
    "buoyancy_held|buoyancy_low|margin_n|0.1|"
    "Lifejacket buoyancy against offshore requirement.",
    "sailing-rope-glove|glove_grip_cn rope_tension_cn|"
    "rope_held|rope_slips|margin_cn|0.1|"
    "Sailing glove grip against rope tension.",
    "sailing-dry-bag|dry_bag_volume_litres gear_volume_litres|"
    "gear_fits|gear_overflows|margin_litres|0.1|"
    "Dry bag volume against gear volume.",
    "sailing-hat-retainer|hat_retainer_cm head_circumference_cm|"
    "hat_retained|hat_lost|margin_cm|0.1|"
    "Hat retainer cord length against head circumference.",
)


C.bps(
    "fishing-sun-protection|sun_protection_bp:bp required_bp:bp|"
    "sun_held|sun_exposed|"
    "Sun protection share against the exposure requirement.",
    "climbing-trouser-stretch|trouser_stretch_bp:bp required_bp:bp|"
    "step_free|step_restricted|"
    "Climbing trouser stretch against high-step requirement.",
)


C.pairs(
    "hat-brim-shade|brim_width_cm face_width_cm|positive,positive|"
    "brim_shades brim_narrow a>=b/2|brim_ratio ratio 0.001|"
    "Hat brim width against face width for shade coverage.",
    "fishing-wader-height|wader_height_cm water_depth_cm|positive,positive|"
    "wader_dry wader_floods a>b|clearance_cm diff 0.1|"
    "Wader height clearance above wading depth.",
    "fishing-rain-shell|rain_jacket_head_mm:i required_mm:i|positive_int,positive_int|"
    "shell_held shell_leaks a>=b|margin_mm diff -|"
    "Rain shell hydrostatic head against the requirement.",
    "fishing-glove-dexterity|glove_finger_openings:i dexterity_required:i|"
    "nonnegative_int,positive_int|dexterity_held dexterity_limited a>=b|margin diff -|"
    "Fingerless glove openings against dexterity need.",
    "climbing-shoe-downturn|shoe_downturn_mm required_mm|decimal,positive|"
    "downturn_aggressive downturn_flat a>=b|margin_mm diff 0.01|"
    "Climbing shoe downturn against route requirement.",
    "climbing-chalk-bag|chalk_bag_volume_ml chalk_g|positive,positive|"
    "chalk_ample chalk_tight a>=b*4|ml_per_gram ratio 0.01|"
    "Chalk bag volume against chalk carried.",
    "climbing-quickdraw-count|quickdraw_count:i route_bolts:i|positive_int,positive_int|"
    "draws_ample draws_short a>=b+2|margin diff -|"
    "Quickdraws carried against route bolt count.",
    "climbing-approach-grip|approach_shoe_grip required_grip|decimal,positive|"
    "grip_held grip_slips a>=b|margin diff 0.001|"
    "Approach shoe grip coefficient against scramble requirement.",
    "surfing-rashguard-upf|rashguard_upf:i required_upf:i|positive_int,positive_int|"
    "upf_held upf_low a>=b|margin diff -|"
    "Rashguard UPF rating against sun requirement.",
    "surfing-reef-booties|bootie_thickness_mm reef_sharpness:i|positive,positive_int|"
    "booties_held booties_cut a>=b|margin_mm diff 0.01|"
    "Reef bootie sole thickness against reef sharpness.",
    "sailing-foul-weather|foul_weather_head_mm:i required_mm:i|positive_int,positive_int|"
    "foulies_held foulies_leak a>=b|margin_mm diff -|"
    "Foul weather gear hydrostatic head against requirement.",
    "sailing-deck-shoe-grip|deck_shoe_grip required_grip|decimal,positive|"
    "grip_held grip_slips a>=b|margin diff 0.001|"
    "Deck shoe wet grip coefficient against requirement.",
    "sailing-salopette-height|salopette_height_cm torso_cm|positive,positive|"
    "bib_high bib_low a>=b/2|bib_share_pct pct -|"
    "Salopette bib height share of torso.",
)

THERMAL_MATERIAL_CALCS: tuple[Calc, ...] = C.calcs
