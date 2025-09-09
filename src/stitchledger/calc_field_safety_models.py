"""Field and ring safety arithmetic split from safety models."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct

C = grouped("quality")


@C("blaze_orange_bp:bp required_bp:bp")
def hunting_blaze_orange(values: Values) -> CalcResult:
    """Blaze orange coverage share against visibility requirement."""
    coverage = values.integer("blaze_orange_bp")
    required = values.integer("required_bp")
    return "visible_held" if coverage >= required else "visible_low", {
        "margin_bp": coverage - required
    }


@C("camo_pattern_scale_cm distance_m")
def hunting_camo_scale(values: Values) -> CalcResult:
    """Camouflage pattern scale against engagement distance."""
    scale = values.positive("camo_pattern_scale_cm")
    distance = values.positive("distance_m")
    return "camo_macro" if scale >= 10 else "camo_micro", {
        "scale_per_metre": v.quantize(scale / distance, "0.001")
    }


@C("boot_insulation_gsm:i temperature_c:s")
def hunting_boot_insulation(values: Values) -> CalcResult:
    """Hunting boot insulation against temperature class."""
    gsm = values.positive_int("boot_insulation_gsm")
    temp = values.decimal("temperature_c")
    return "boots_warm" if gsm >= 400 or temp >= 0 else "boots_cold", {"gsm": gsm}


@C("jacket_pocket_count:i shells:i")
def hunting_shell_pockets(values: Values) -> CalcResult:
    """Shell pocket provision against shells carried."""
    pockets = values.positive_int("jacket_pocket_count")
    shells = values.positive_int("shells")
    return "shells_carried" if pockets * 10 >= shells else "shells_short", {
        "shells_per_pocket": v.quantize(Decimal(shells) / pockets, "0.01")
    }


@C("scent_control_bp:bp required_bp:bp")
def hunting_scent_control(values: Values) -> CalcResult:
    """Scent control treatment share against requirement."""
    control = values.integer("scent_control_bp")
    required = values.integer("required_bp")
    return "scent_held" if control >= required else "scent_detectable", {
        "margin_bp": control - required
    }


@C("glove_trigger_finger_mm required_mm")
def hunting_trigger_glove(values: Values) -> CalcResult:
    """Trigger finger glove thickness against feel requirement."""
    thickness = values.positive("glove_trigger_finger_mm")
    required = values.positive("required_mm")
    return "trigger_feel_held" if thickness <= required else "trigger_numb", {
        "margin_mm": v.quantize(required - thickness, "0.01")
    }


@C("pack_volume_litres load_kg")
def hunting_pack_load(values: Values) -> CalcResult:
    """Hunting pack load density against carry comfort."""
    volume = values.positive("pack_volume_litres")
    load = values.positive("load_kg")
    return "pack_heavy" if load > 15 else "pack_standard", {
        "kg_per_litre": v.quantize(load / volume, "0.001")
    }


@C("quiet_fabric_db limit_db")
def hunting_quiet_fabric(values: Values) -> CalcResult:
    """Fabric noise level against quiet requirement."""
    noise = values.decimal("quiet_fabric_db")
    limit = values.positive("limit_db")
    return "fabric_quiet" if noise <= limit else "fabric_noisy", {
        "margin_db": v.quantize(limit - noise, "0.1")
    }


@C("glove_weight_oz required_oz")
def boxing_glove_weight(values: Values) -> CalcResult:
    """Boxing glove weight against the bout requirement."""
    weight = values.positive("glove_weight_oz")
    required = values.positive("required_oz")
    return "glove_class_held" if weight >= required else "glove_light", {
        "margin_oz": v.quantize(weight - required, "0.1")
    }


@C("hand_wrap_length_m hand_circumference_cm")
def boxing_hand_wrap(values: Values) -> CalcResult:
    """Hand wrap length in wraps around the hand."""
    wrap = values.positive("hand_wrap_length_m")
    hand = values.positive("hand_circumference_cm")
    wraps = wrap * 100 / hand
    return "wrap_ample" if wraps >= 20 else "wrap_short", {"wraps": v.quantize(wraps, "0.1")}


@C("headguard_coverage_bp:bp required_bp:bp")
def boxing_headguard(values: Values) -> CalcResult:
    """Headguard coverage share against sparring requirement."""
    coverage = values.integer("headguard_coverage_bp")
    required = values.integer("required_bp")
    return "headguard_held" if coverage >= required else "headguard_gap", {
        "margin_bp": coverage - required
    }


@C("mouthguard_thickness_mm required_mm")
def boxing_mouthguard(values: Values) -> CalcResult:
    """Mouthguard thickness against impact requirement."""
    thickness = values.positive("mouthguard_thickness_mm")
    required = values.positive("required_mm")
    return "mouthguard_held" if thickness >= required else "mouthguard_thin", {
        "margin_mm": v.quantize(thickness - required, "0.01")
    }


@C("shorts_length_cm thigh_cm")
def boxing_shorts_length(values: Values) -> CalcResult:
    """Boxing shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("boot_height_cm ankle_cm")
def boxing_boot_height(values: Values) -> CalcResult:
    """Boxing boot height above the ankle."""
    boot = values.positive("boot_height_cm")
    ankle = values.positive("ankle_cm")
    return "ankle_supported" if boot > ankle else "ankle_exposed", {
        "margin_cm": v.quantize(boot - ankle, "0.1")
    }


@C("robe_length_cm torso_cm")
def boxing_robe_length(values: Values) -> CalcResult:
    """Ring robe length share of torso."""
    robe = values.positive("robe_length_cm")
    torso = values.positive("torso_cm")
    return "robe_long" if robe >= torso * Decimal("1.5") else "robe_short", {
        "robe_share_pct": pct(robe, torso)
    }


@C("groin_guard_coverage_bp:bp required_bp:bp")
def boxing_groin_guard(values: Values) -> CalcResult:
    """Groin guard coverage share against requirement."""
    coverage = values.integer("groin_guard_coverage_bp")
    required = values.integer("required_bp")
    return "guard_held" if coverage >= required else "guard_gap", {"margin_bp": coverage - required}


@C("helmet_grille_gap_mm ball_diameter_mm")
def cricket_helmet_grille(values: Values) -> CalcResult:
    """Helmet grille gap against ball diameter exclusion."""
    gap = values.positive("helmet_grille_gap_mm")
    ball = values.positive("ball_diameter_mm")
    return "ball_excluded" if gap < ball else "ball_enters", {"gap_share_pct": pct(gap, ball)}


@C("pad_length_cm shin_cm")
def cricket_pad_length(values: Values) -> CalcResult:
    """Batting pad length coverage of the shin."""
    pad = values.positive("pad_length_cm")
    shin = values.positive("shin_cm")
    return "shin_covered" if pad >= shin else "shin_exposed", {"coverage_pct": pct(pad, shin)}


@C("glove_padding_mm required_mm")
def cricket_glove_padding(values: Values) -> CalcResult:
    """Batting glove padding against impact requirement."""
    padding = values.positive("glove_padding_mm")
    required = values.positive("required_mm")
    return "padding_held" if padding >= required else "padding_thin", {
        "margin_mm": v.quantize(padding - required, "0.01")
    }


@C("box_coverage_bp:bp required_bp:bp")
def cricket_abdominal_guard(values: Values) -> CalcResult:
    """Abdominal guard coverage share against requirement."""
    coverage = values.integer("box_coverage_bp")
    required = values.integer("required_bp")
    return "guard_held" if coverage >= required else "guard_gap", {"margin_bp": coverage - required}


@C("thigh_pad_coverage_bp:bp required_bp:bp")
def cricket_thigh_pad(values: Values) -> CalcResult:
    """Thigh pad coverage share against requirement."""
    coverage = values.integer("thigh_pad_coverage_bp")
    required = values.integer("required_bp")
    return "thigh_covered" if coverage >= required else "thigh_exposed", {
        "margin_bp": coverage - required
    }


@C("spike_count:i sole_area_cm2")
def cricket_spike_density(values: Values) -> CalcResult:
    """Cricket shoe spike density over the sole."""
    spikes = values.positive_int("spike_count")
    sole = values.positive("sole_area_cm2")
    density = spikes * 100 / sole
    return "traction_held" if density >= 6 else "traction_sparse", {
        "spikes_per_100cm2": v.quantize(density, "0.01")
    }


@C("sweater_weight_g body_weight_kg")
def cricket_sweater_weight(values: Values) -> CalcResult:
    """Cricket sweater weight in grams per kilogram of body weight."""
    sweater = values.positive("sweater_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = sweater / body
    return "sweater_light" if per_kg <= 9 else "sweater_heavy", {
        "g_per_kg": v.quantize(per_kg, "0.01")
    }


@C("trouser_length_cm leg_cm")
def cricket_trouser_length(values: Values) -> CalcResult:
    """Cricket trouser length coverage of the leg."""
    trouser = values.positive("trouser_length_cm")
    leg = values.positive("leg_cm")
    return "trouser_full" if trouser >= leg else "trouser_short", {
        "coverage_pct": pct(trouser, leg)
    }


@C("shin_guard_length_cm shin_cm")
def hockey_shin_guard(values: Values) -> CalcResult:
    """Shin guard length coverage of the shin."""
    guard = values.positive("shin_guard_length_cm")
    shin = values.positive("shin_cm")
    return "shin_covered" if guard >= shin else "shin_exposed", {"coverage_pct": pct(guard, shin)}


@C("glove_padding_mm required_mm")
def hockey_glove_padding(values: Values) -> CalcResult:
    """Hockey glove padding against stick impact requirement."""
    padding = values.positive("glove_padding_mm")
    required = values.positive("required_mm")
    return "padding_held" if padding >= required else "padding_thin", {
        "margin_mm": v.quantize(padding - required, "0.01")
    }


@C("mouthguard_thickness_mm required_mm")
def hockey_mouthguard(values: Values) -> CalcResult:
    """Hockey mouthguard thickness against requirement."""
    thickness = values.positive("mouthguard_thickness_mm")
    required = values.positive("required_mm")
    return "mouthguard_held" if thickness >= required else "mouthguard_thin", {
        "margin_mm": v.quantize(thickness - required, "0.01")
    }


@C("skirt_length_cm thigh_cm")
def hockey_skirt_length(values: Values) -> CalcResult:
    """Hockey skirt length proportion of thigh."""
    skirt = values.positive("skirt_length_cm")
    thigh = values.positive("thigh_cm")
    return "skirt_classic" if skirt >= thigh * Decimal("0.8") else "skirt_short", {
        "skirt_share_pct": pct(skirt, thigh)
    }


@C("shoe_stud_count:i sole_area_cm2")
def hockey_stud_density(values: Values) -> CalcResult:
    """Hockey shoe stud density over the sole."""
    studs = values.positive_int("shoe_stud_count")
    sole = values.positive("sole_area_cm2")
    density = studs * 100 / sole
    return "traction_held" if density >= 8 else "traction_sparse", {
        "studs_per_100cm2": v.quantize(density, "0.01")
    }


@C("sock_height_cm shin_cm")
def hockey_sock_height(values: Values) -> CalcResult:
    """Hockey sock height coverage of the shin."""
    sock = values.positive("sock_height_cm")
    shin = values.positive("shin_cm")
    return "shin_covered" if sock >= shin else "shin_exposed", {"coverage_pct": pct(sock, shin)}


@C("face_mask_gap_mm ball_diameter_mm")
def hockey_face_mask(values: Values) -> CalcResult:
    """Face mask gap against ball diameter exclusion."""
    gap = values.positive("face_mask_gap_mm")
    ball = values.positive("ball_diameter_mm")
    return "ball_excluded" if gap < ball else "ball_enters", {"gap_share_pct": pct(gap, ball)}


@C("kit_weight_g body_weight_kg")
def hockey_kit_weight(values: Values) -> CalcResult:
    """Hockey kit weight in grams per kilogram of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = kit / body
    return "kit_light" if per_kg <= 12 else "kit_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


FIELD_SAFETY_CALCS: tuple[Calc, ...] = C.calcs
