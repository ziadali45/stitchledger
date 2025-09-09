"""Sport-kit arithmetic: archery, football, basketball, rugby, golf.

Kit calculators state coverage, weight and grip margins for sport
garments from measured garment and body dimensions, so a kit spec
can be checked against the wearer before bulk cutting.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct

C = grouped("production")


@C("arm_guard_length_cm forearm_cm")
def archery_arm_guard(values: Values) -> CalcResult:
    """Arm guard coverage of the forearm against string slap."""
    guard = values.positive("arm_guard_length_cm")
    forearm = values.positive("forearm_cm")
    return "forearm_covered" if guard >= forearm * Decimal("0.7") else "forearm_exposed", {
        "coverage_pct": pct(guard, forearm)
    }


@C("chest_guard_coverage_bp:bp required_bp:bp")
def archery_chest_guard(values: Values) -> CalcResult:
    """Chest guard coverage share against string clearance."""
    coverage = values.integer("chest_guard_coverage_bp")
    required = values.integer("required_bp")
    return "chest_covered" if coverage >= required else "chest_exposed", {
        "margin_bp": coverage - required
    }


@C("finger_tab_thickness_mm draw_weight_kg")
def archery_finger_tab(values: Values) -> CalcResult:
    """Finger tab thickness against draw weight protection."""
    thickness = values.positive("finger_tab_thickness_mm")
    draw = values.positive("draw_weight_kg")
    return "tab_protects" if thickness * 10 >= draw else "tab_thin", {
        "mm_per_kg": v.quantize(thickness / draw, "0.001")
    }


@C("quiver_capacity:i arrows:i")
def archery_quiver_capacity(values: Values) -> CalcResult:
    """Quiver capacity against arrows carried."""
    capacity = values.positive_int("quiver_capacity")
    arrows = values.positive_int("arrows")
    return "arrows_carried" if capacity >= arrows else "arrows_short", {"margin": capacity - arrows}


@C("sleeve_tightness_bp:bp required_bp:bp")
def archery_sleeve_clearance(values: Values) -> CalcResult:
    """Bow arm sleeve tightness for string clearance."""
    tightness = values.integer("sleeve_tightness_bp")
    required = values.integer("required_bp")
    return "sleeve_clear" if tightness >= required else "sleeve_catches", {
        "margin_bp": tightness - required
    }


@C("hat_brim_cm face_width_cm")
def archery_hat_brim(values: Values) -> CalcResult:
    """Archery hat brim shade without string interference."""
    brim = values.positive("hat_brim_cm")
    face = values.positive("face_width_cm")
    return "brim_shades" if brim >= face / 2 else "brim_narrow", {
        "brim_ratio": v.quantize(brim / face, "0.001")
    }


@C("shoe_grip required_grip")
def archery_stance_grip(values: Values) -> CalcResult:
    """Stance shoe grip coefficient against requirement."""
    grip = values.decimal("shoe_grip")
    required = values.positive("required_grip")
    return "stance_held" if grip >= required else "stance_slips", {
        "margin": v.quantize(grip - required, "0.001")
    }


@C("bow_sling_length_cm wrist_cm")
def archery_bow_sling(values: Values) -> CalcResult:
    """Bow sling length against wrist circumference."""
    sling = values.positive("bow_sling_length_cm")
    wrist = values.positive("wrist_cm")
    return "sling_retains" if sling >= wrist else "sling_tight", {
        "margin_cm": v.quantize(sling - wrist, "0.1")
    }


@C("shirt_number_height_cm required_cm")
def football_number_height(values: Values) -> CalcResult:
    """Shirt number height against visibility requirement."""
    height = values.positive("shirt_number_height_cm")
    required = values.positive("required_cm")
    return "number_visible" if height >= required else "number_small", {
        "margin_cm": v.quantize(height - required, "0.1")
    }


@C("shorts_length_cm thigh_cm")
def football_shorts_length(values: Values) -> CalcResult:
    """Football shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh * Decimal("0.8") else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("sock_height_cm shin_cm")
def football_sock_height(values: Values) -> CalcResult:
    """Football sock height coverage of the shin."""
    sock = values.positive("sock_height_cm")
    shin = values.positive("shin_cm")
    return "shin_covered" if sock >= shin else "shin_exposed", {"coverage_pct": pct(sock, shin)}


@C("shin_pad_length_cm shin_cm")
def football_shin_pad(values: Values) -> CalcResult:
    """Shin pad length coverage of the shin bone."""
    pad = values.positive("shin_pad_length_cm")
    shin = values.positive("shin_cm")
    return "pad_covered" if pad >= shin * Decimal("0.7") else "pad_short", {
        "coverage_pct": pct(pad, shin)
    }


@C("boot_stud_length_mm pitch_hardness:i")
def football_stud_length(values: Values) -> CalcResult:
    """Boot stud length against pitch hardness class."""
    stud = values.positive("boot_stud_length_mm")
    hardness = values.positive_int("pitch_hardness")
    return "studs_matched" if (stud >= 15) == (hardness <= 5) else "studs_mismatched", {
        "stud_mm": v.quantize(stud, "0.1")
    }


@C("goalkeeper_glove_size_cm hand_cm")
def football_goalkeeper_glove(values: Values) -> CalcResult:
    """Goalkeeper glove length ease over the hand."""
    glove = values.positive("goalkeeper_glove_size_cm")
    hand = values.positive("hand_cm")
    return "glove_fits" if glove >= hand else "glove_tight", {
        "ease_cm": v.quantize(glove - hand, "0.1")
    }


@C("kit_weight_g body_weight_kg")
def football_kit_weight(values: Values) -> CalcResult:
    """Full kit weight share of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    share = pct(kit, body * 1000)
    return "kit_light" if share <= 1 else "kit_heavy", {"share_pct": share}


@C("training_bib_count:i squad_size:i")
def football_training_bibs(values: Values) -> CalcResult:
    """Training bib provision against squad size."""
    bibs = values.positive_int("training_bib_count")
    squad = values.positive_int("squad_size")
    return "bibs_ample" if bibs >= squad else "bibs_short", {"margin": bibs - squad}


@C("jersey_length_cm torso_cm")
def basketball_jersey_length(values: Values) -> CalcResult:
    """Basketball jersey length share of torso."""
    jersey = values.positive("jersey_length_cm")
    torso = values.positive("torso_cm")
    return "jersey_long" if jersey >= torso else "jersey_short", {
        "jersey_share_pct": pct(jersey, torso)
    }


@C("shorts_length_cm thigh_cm")
def basketball_shorts_length(values: Values) -> CalcResult:
    """Basketball shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("shoe_ankle_height_cm ankle_cm")
def basketball_shoe_ankle(values: Values) -> CalcResult:
    """High-top shoe height above the ankle."""
    shoe = values.positive("shoe_ankle_height_cm")
    ankle = values.positive("ankle_cm")
    return "ankle_supported" if shoe > ankle else "ankle_low", {
        "margin_cm": v.quantize(shoe - ankle, "0.1")
    }


@C("compression_tights_bp:bp required_bp:bp")
def basketball_compression_tights(values: Values) -> CalcResult:
    """Compression tights level against requirement."""
    compression = values.integer("compression_tights_bp")
    required = values.integer("required_bp")
    return "compression_held" if compression >= required else "compression_light", {
        "margin_bp": compression - required
    }


@C("headband_absorbency_ml sweat_ml")
def basketball_headband(values: Values) -> CalcResult:
    """Headband absorbency against game sweat volume."""
    absorbency = values.positive("headband_absorbency_ml")
    sweat = values.positive("sweat_ml")
    return "headband_holds" if absorbency >= sweat else "headband_saturated", {
        "margin_ml": v.quantize(absorbency - sweat, "0.1")
    }


@C("warmup_pants_length_cm leg_cm")
def basketball_warmup_pants(values: Values) -> CalcResult:
    """Warm-up pants length coverage of the leg."""
    pants = values.positive("warmup_pants_length_cm")
    leg = values.positive("leg_cm")
    return "pants_full" if pants >= leg else "pants_short", {"coverage_pct": pct(pants, leg)}


@C("shooting_sleeve_compression_bp:bp required_bp:bp")
def basketball_shooting_sleeve(values: Values) -> CalcResult:
    """Shooting sleeve compression against requirement."""
    compression = values.integer("shooting_sleeve_compression_bp")
    required = values.integer("required_bp")
    return "sleeve_held" if compression >= required else "sleeve_light", {
        "margin_bp": compression - required
    }


@C("kit_weight_g body_weight_kg")
def basketball_kit_weight(values: Values) -> CalcResult:
    """Basketball kit weight in grams per kilogram of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = kit / body
    return "kit_light" if per_kg <= 10 else "kit_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


@C("jersey_tightness_bp:bp required_bp:bp")
def rugby_jersey_tightness(values: Values) -> CalcResult:
    """Rugby jersey tightness against tackle-grab resistance."""
    tightness = values.integer("jersey_tightness_bp")
    required = values.integer("required_bp")
    return "jersey_held" if tightness >= required else "jersey_grabbed", {
        "margin_bp": tightness - required
    }


@C("shorts_length_cm thigh_cm")
def rugby_shorts_length(values: Values) -> CalcResult:
    """Rugby shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh * Decimal("0.8") else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("scrum_cap_coverage_bp:bp required_bp:bp")
def rugby_scrum_cap(values: Values) -> CalcResult:
    """Scrum cap coverage share against requirement."""
    coverage = values.integer("scrum_cap_coverage_bp")
    required = values.integer("required_bp")
    return "cap_held" if coverage >= required else "cap_gap", {"margin_bp": coverage - required}


@C("shoulder_pad_thickness_mm required_mm")
def rugby_shoulder_pad(values: Values) -> CalcResult:
    """Shoulder pad thickness against impact requirement."""
    thickness = values.positive("shoulder_pad_thickness_mm")
    required = values.positive("required_mm")
    return "pad_held" if thickness >= required else "pad_thin", {
        "margin_mm": v.quantize(thickness - required, "0.01")
    }


@C("boot_stud_length_mm pitch_hardness:i")
def rugby_stud_length(values: Values) -> CalcResult:
    """Rugby boot stud length against pitch hardness and scrum load."""
    stud = values.positive("boot_stud_length_mm")
    hardness = values.positive_int("pitch_hardness")
    grip_index = stud * 10 - hardness * 5
    return "studs_matched" if grip_index >= 100 else "studs_mismatched", {
        "grip_index": v.quantize(grip_index, "0.1")
    }


@C("sock_height_cm shin_cm")
def rugby_sock_height(values: Values) -> CalcResult:
    """Rugby sock height coverage of the shin."""
    sock = values.positive("sock_height_cm")
    shin = values.positive("shin_cm")
    return "shin_covered" if sock >= shin else "shin_exposed", {"coverage_pct": pct(sock, shin)}


@C("mouthguard_thickness_mm required_mm")
def rugby_mouthguard(values: Values) -> CalcResult:
    """Rugby mouthguard double-layer thickness against requirement."""
    thickness = values.positive("mouthguard_thickness_mm")
    required = values.positive("required_mm")
    layers = thickness / required
    return "mouthguard_held" if layers >= Decimal("1.2") else "mouthguard_thin", {
        "layer_ratio": v.quantize(layers, "0.001")
    }


@C("kit_weight_g body_weight_kg")
def rugby_kit_weight(values: Values) -> CalcResult:
    """Rugby kit weight including pads as share of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    share = pct(kit, body * 1000)
    return "kit_light" if share <= Decimal("1.2") else "kit_heavy", {"kit_share_pct": share}


@C("polo_shirt_length_cm torso_cm")
def golf_polo_length(values: Values) -> CalcResult:
    """Golf polo length share of torso for tuck retention."""
    polo = values.positive("polo_shirt_length_cm")
    torso = values.positive("torso_cm")
    return "polo_tucked" if polo >= torso else "polo_rides_up", {"polo_share_pct": pct(polo, torso)}


@C("trouser_break_cm inseam_cm")
def golf_trouser_break(values: Values) -> CalcResult:
    """Golf trouser break over the shoe as inseam share."""
    break_cm = values.decimal("trouser_break_cm")
    inseam = values.positive("inseam_cm")
    return "break_classic" if break_cm >= 2 else "break_short", {
        "break_share_pct": pct(break_cm, inseam)
    }


@C("spike_count:i sole_area_cm2")
def golf_spike_density(values: Values) -> CalcResult:
    """Golf shoe spike density over the sole."""
    spikes = values.positive_int("spike_count")
    sole = values.positive("sole_area_cm2")
    density = spikes * 100 / sole
    return "traction_held" if density >= 8 else "traction_sparse", {
        "spikes_per_100cm2": v.quantize(density, "0.01")
    }


@C("glove_thickness_mm grip_diameter_mm")
def golf_glove_thickness(values: Values) -> CalcResult:
    """Golf glove thickness against grip diameter feel."""
    thickness = values.positive("glove_thickness_mm")
    grip = values.positive("grip_diameter_mm")
    return "feel_held" if thickness <= Decimal("0.6") else "feel_dulled", {
        "thickness_share_pct": pct(thickness, grip)
    }


@C("cap_brim_cm face_width_cm")
def golf_cap_brim(values: Values) -> CalcResult:
    """Golf cap brim shade proportion."""
    brim = values.positive("cap_brim_cm")
    face = values.positive("face_width_cm")
    return "brim_shades" if brim >= face / 2 else "brim_narrow", {
        "brim_ratio": v.quantize(brim / face, "0.001")
    }


@C("rain_jacket_head_mm required_mm")
def golf_rain_jacket(values: Values) -> CalcResult:
    """Golf rain jacket waterproof head against requirement."""
    head = values.positive("rain_jacket_head_mm")
    required = values.positive("required_mm")
    return "rain_held" if head >= required else "rain_leaks", {
        "margin_mm": v.quantize(head - required, "1")
    }


@C("sweater_weight_g body_weight_kg")
def golf_sweater_weight(values: Values) -> CalcResult:
    """Golf sweater weight in grams per kilogram of body weight."""
    sweater = values.positive("sweater_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = sweater / body
    return "sweater_light" if per_kg <= 8 else "sweater_heavy", {
        "g_per_kg": v.quantize(per_kg, "0.01")
    }


@C("shorts_length_cm thigh_cm")
def golf_shorts_length(values: Values) -> CalcResult:
    """Golf shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh * Decimal("0.9") else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


SPORT_KIT_CALCS: tuple[Calc, ...] = C.calcs
