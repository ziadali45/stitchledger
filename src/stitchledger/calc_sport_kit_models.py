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


@C("boot_stud_length_mm pitch_hardness:i")
def football_stud_length(values: Values) -> CalcResult:
    """Boot stud length against pitch hardness class."""
    stud = values.positive("boot_stud_length_mm")
    hardness = values.positive_int("pitch_hardness")
    return "studs_matched" if (stud >= 15) == (hardness <= 5) else "studs_mismatched", {
        "stud_mm": v.quantize(stud, "0.1")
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


@C("boot_stud_length_mm pitch_hardness:i")
def rugby_stud_length(values: Values) -> CalcResult:
    """Rugby boot stud length against pitch hardness and scrum load."""
    stud = values.positive("boot_stud_length_mm")
    hardness = values.positive_int("pitch_hardness")
    grip_index = stud * 10 - hardness * 5
    return "studs_matched" if grip_index >= 100 else "studs_mismatched", {
        "grip_index": v.quantize(grip_index, "0.1")
    }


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


C.shares(
    "archery-arm-guard|arm_guard_length_cm forearm_cm|"
    "0.7|forearm_covered|forearm_exposed|coverage_pct|"
    "Arm guard coverage of the forearm against string slap.",
    "football-shorts-length|shorts_length_cm thigh_cm|"
    "0.8|shorts_classic|shorts_short|shorts_share_pct|"
    "Football shorts length proportion of thigh.",
    "football-sock-height|sock_height_cm shin_cm|"
    "1|shin_covered|shin_exposed|coverage_pct|"
    "Football sock height coverage of the shin.",
    "football-shin-pad|shin_pad_length_cm shin_cm|"
    "0.7|pad_covered|pad_short|coverage_pct|"
    "Shin pad length coverage of the shin bone.",
    "basketball-warmup-pants|warmup_pants_length_cm leg_cm|"
    "1|pants_full|pants_short|coverage_pct|"
    "Warm-up pants length coverage of the leg.",
    "rugby-shorts-length|shorts_length_cm thigh_cm|"
    "0.8|shorts_classic|shorts_short|shorts_share_pct|"
    "Rugby shorts length proportion of thigh.",
    "rugby-sock-height|sock_height_cm shin_cm|"
    "1|shin_covered|shin_exposed|coverage_pct|"
    "Rugby sock height coverage of the shin.",
    "golf-polo-length|polo_shirt_length_cm torso_cm|"
    "1|polo_tucked|polo_rides_up|polo_share_pct|"
    "Golf polo length share of torso for tuck retention.",
    "golf-shorts-length|shorts_length_cm thigh_cm|"
    "0.9|shorts_classic|shorts_short|shorts_share_pct|"
    "Golf shorts length proportion of thigh.",
)


C.bps(
    "archery-chest-guard|chest_guard_coverage_bp:bp required_bp:bp|"
    "chest_covered|chest_exposed|"
    "Chest guard coverage share against string clearance.",
    "archery-sleeve-clearance|sleeve_tightness_bp:bp required_bp:bp|"
    "sleeve_clear|sleeve_catches|"
    "Bow arm sleeve tightness for string clearance.",
    "basketball-compression-tights|compression_tights_bp:bp required_bp:bp|"
    "compression_held|compression_light|"
    "Compression tights level against requirement.",
    "basketball-shooting-sleeve|shooting_sleeve_compression_bp:bp required_bp:bp|"
    "sleeve_held|sleeve_light|"
    "Shooting sleeve compression against requirement.",
    "rugby-jersey-tightness|jersey_tightness_bp:bp required_bp:bp|"
    "jersey_held|jersey_grabbed|"
    "Rugby jersey tightness against tackle-grab resistance.",
    "rugby-scrum-cap|scrum_cap_coverage_bp:bp required_bp:bp|"
    "cap_held|cap_gap|"
    "Scrum cap coverage share against requirement.",
)


C.margins(
    "archery-bow-sling|bow_sling_length_cm wrist_cm|"
    "sling_retains|sling_tight|margin_cm|0.1|"
    "Bow sling length against wrist circumference.",
    "football-number-height|shirt_number_height_cm required_cm|"
    "number_visible|number_small|margin_cm|0.1|"
    "Shirt number height against visibility requirement.",
    "football-goalkeeper-glove|goalkeeper_glove_size_cm hand_cm|"
    "glove_fits|glove_tight|ease_cm|0.1|"
    "Goalkeeper glove length ease over the hand.",
    "basketball-headband|headband_absorbency_ml sweat_ml|"
    "headband_holds|headband_saturated|margin_ml|0.1|"
    "Headband absorbency against game sweat volume.",
    "rugby-shoulder-pad|shoulder_pad_thickness_mm required_mm|"
    "pad_held|pad_thin|margin_mm|0.01|"
    "Shoulder pad thickness against impact requirement.",
    "golf-rain-jacket|rain_jacket_head_mm required_mm|"
    "rain_held|rain_leaks|margin_mm|1|"
    "Golf rain jacket waterproof head against requirement.",
)


C.per_kgs(
    "basketball-kit-weight|kit_weight_g body_weight_kg|"
    "10|kit_light|kit_heavy|"
    "Basketball kit weight in grams per kilogram of body weight.",
    "golf-sweater-weight|sweater_weight_g body_weight_kg|"
    "8|sweater_light|sweater_heavy|"
    "Golf sweater weight in grams per kilogram of body weight.",
)


SPORT_KIT_CALCS: tuple[Calc, ...] = C.calcs
