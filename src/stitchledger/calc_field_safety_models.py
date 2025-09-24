"""Field and ring safety arithmetic split from safety models."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct

C = grouped("quality")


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


@C("hand_wrap_length_m hand_circumference_cm")
def boxing_hand_wrap(values: Values) -> CalcResult:
    """Hand wrap length in wraps around the hand."""
    wrap = values.positive("hand_wrap_length_m")
    hand = values.positive("hand_circumference_cm")
    wraps = wrap * 100 / hand
    return "wrap_ample" if wraps >= 20 else "wrap_short", {"wraps": v.quantize(wraps, "0.1")}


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


@C("helmet_grille_gap_mm ball_diameter_mm")
def cricket_helmet_grille(values: Values) -> CalcResult:
    """Helmet grille gap against ball diameter exclusion."""
    gap = values.positive("helmet_grille_gap_mm")
    ball = values.positive("ball_diameter_mm")
    return "ball_excluded" if gap < ball else "ball_enters", {"gap_share_pct": pct(gap, ball)}


@C("spike_count:i sole_area_cm2")
def cricket_spike_density(values: Values) -> CalcResult:
    """Cricket shoe spike density over the sole."""
    spikes = values.positive_int("spike_count")
    sole = values.positive("sole_area_cm2")
    density = spikes * 100 / sole
    return "traction_held" if density >= 6 else "traction_sparse", {
        "spikes_per_100cm2": v.quantize(density, "0.01")
    }


@C("trouser_length_cm leg_cm")
def cricket_trouser_length(values: Values) -> CalcResult:
    """Cricket trouser length coverage of the leg."""
    trouser = values.positive("trouser_length_cm")
    leg = values.positive("leg_cm")
    return "trouser_full" if trouser >= leg else "trouser_short", {
        "coverage_pct": pct(trouser, leg)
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


@C("face_mask_gap_mm ball_diameter_mm")
def hockey_face_mask(values: Values) -> CalcResult:
    """Face mask gap against ball diameter exclusion."""
    gap = values.positive("face_mask_gap_mm")
    ball = values.positive("ball_diameter_mm")
    return "ball_excluded" if gap < ball else "ball_enters", {"gap_share_pct": pct(gap, ball)}


C.bps(
    "hunting-blaze-orange|blaze_orange_bp:bp required_bp:bp|"
    "visible_held|visible_low|"
    "Blaze orange coverage share against visibility requirement.",
    "hunting-scent-control|scent_control_bp:bp required_bp:bp|"
    "scent_held|scent_detectable|"
    "Scent control treatment share against requirement.",
    "boxing-headguard|headguard_coverage_bp:bp required_bp:bp|"
    "headguard_held|headguard_gap|"
    "Headguard coverage share against sparring requirement.",
    "boxing-groin-guard|groin_guard_coverage_bp:bp required_bp:bp|"
    "guard_held|guard_gap|"
    "Groin guard coverage share against requirement.",
    "cricket-abdominal-guard|box_coverage_bp:bp required_bp:bp|"
    "guard_held|guard_gap|"
    "Abdominal guard coverage share against requirement.",
    "cricket-thigh-pad|thigh_pad_coverage_bp:bp required_bp:bp|"
    "thigh_covered|thigh_exposed|"
    "Thigh pad coverage share against requirement.",
)


C.margins(
    "boxing-glove-weight|glove_weight_oz required_oz|"
    "glove_class_held|glove_light|margin_oz|0.1|"
    "Boxing glove weight against the bout requirement.",
    "boxing-mouthguard|mouthguard_thickness_mm required_mm|"
    "mouthguard_held|mouthguard_thin|margin_mm|0.01|"
    "Mouthguard thickness against impact requirement.",
    "cricket-glove-padding|glove_padding_mm required_mm|"
    "padding_held|padding_thin|margin_mm|0.01|"
    "Batting glove padding against impact requirement.",
    "hockey-glove-padding|glove_padding_mm required_mm|"
    "padding_held|padding_thin|margin_mm|0.01|"
    "Hockey glove padding against stick impact requirement.",
    "hockey-mouthguard|mouthguard_thickness_mm required_mm|"
    "mouthguard_held|mouthguard_thin|margin_mm|0.01|"
    "Hockey mouthguard thickness against requirement.",
)


C.shares(
    "boxing-robe-length|robe_length_cm torso_cm|"
    "1.5|robe_long|robe_short|robe_share_pct|"
    "Ring robe length share of torso.",
    "cricket-pad-length|pad_length_cm shin_cm|"
    "1|shin_covered|shin_exposed|coverage_pct|"
    "Batting pad length coverage of the shin.",
    "hockey-shin-guard|shin_guard_length_cm shin_cm|"
    "1|shin_covered|shin_exposed|coverage_pct|"
    "Shin guard length coverage of the shin.",
    "hockey-skirt-length|skirt_length_cm thigh_cm|"
    "0.8|skirt_classic|skirt_short|skirt_share_pct|"
    "Hockey skirt length proportion of thigh.",
    "hockey-sock-height|sock_height_cm shin_cm|"
    "1|shin_covered|shin_exposed|coverage_pct|"
    "Hockey sock height coverage of the shin.",
)


C.per_kgs(
    "cricket-sweater-weight|sweater_weight_g body_weight_kg|"
    "9|sweater_light|sweater_heavy|"
    "Cricket sweater weight in grams per kilogram of body weight.",
    "hockey-kit-weight|kit_weight_g body_weight_kg|"
    "12|kit_light|kit_heavy|"
    "Hockey kit weight in grams per kilogram of body weight.",
)


FIELD_SAFETY_CALCS: tuple[Calc, ...] = C.calcs
