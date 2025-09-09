"""Court and field kit arithmetic: baseball, volleyball, squash.

Kit calculators state coverage, weight and grip margins for court
and field garments from measured garment and body dimensions.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct

C = grouped("production")


@C("jersey_length_cm torso_cm")
def baseball_jersey_length(values: Values) -> CalcResult:
    """Baseball jersey length share of torso."""
    jersey = values.positive("jersey_length_cm")
    torso = values.positive("torso_cm")
    return "jersey_tucked" if jersey >= torso else "jersey_short", {
        "jersey_share_pct": pct(jersey, torso)
    }


@C("pants_length_cm leg_cm")
def baseball_pants_length(values: Values) -> CalcResult:
    """Baseball pants length coverage of the leg."""
    pants = values.positive("pants_length_cm")
    leg = values.positive("leg_cm")
    return "pants_full" if pants >= leg else "pants_knicker", {"coverage_pct": pct(pants, leg)}


@C("cap_brim_cm face_width_cm")
def baseball_cap_brim(values: Values) -> CalcResult:
    """Baseball cap brim shade proportion."""
    brim = values.positive("cap_brim_cm")
    face = values.positive("face_width_cm")
    return "brim_shades" if brim >= face / 2 else "brim_narrow", {
        "brim_ratio": v.quantize(brim / face, "0.001")
    }


@C("batting_glove_thickness_mm required_mm")
def baseball_batting_glove(values: Values) -> CalcResult:
    """Batting glove thickness against grip requirement."""
    thickness = values.positive("batting_glove_thickness_mm")
    required = values.positive("required_mm")
    return "grip_held" if thickness >= required else "grip_thin", {
        "margin_mm": v.quantize(thickness - required, "0.01")
    }


@C("cleat_count:i sole_area_cm2")
def baseball_cleat_density(values: Values) -> CalcResult:
    """Baseball cleat density over the sole."""
    cleats = values.positive_int("cleat_count")
    sole = values.positive("sole_area_cm2")
    density = cleats * 100 / sole
    return "traction_held" if density >= 7 else "traction_sparse", {
        "cleats_per_100cm2": v.quantize(density, "0.01")
    }


@C("sliding_short_padding_mm required_mm")
def baseball_sliding_short(values: Values) -> CalcResult:
    """Sliding short padding against abrasion requirement."""
    padding = values.positive("sliding_short_padding_mm")
    required = values.positive("required_mm")
    return "slide_protected" if padding >= required else "slide_exposed", {
        "margin_mm": v.quantize(padding - required, "0.01")
    }


@C("undershirt_weight_g body_weight_kg")
def baseball_undershirt_weight(values: Values) -> CalcResult:
    """Undershirt weight in grams per kilogram of body weight."""
    shirt = values.positive("undershirt_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = shirt / body
    return "shirt_light" if per_kg <= 3 else "shirt_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


@C("belt_length_cm waist_cm")
def baseball_belt_length(values: Values) -> CalcResult:
    """Baseball belt length ease over the waist."""
    belt = values.positive("belt_length_cm")
    waist = values.positive("waist_cm")
    return "belt_fits" if belt >= waist + 10 else "belt_short", {
        "ease_cm": v.quantize(belt - waist, "0.1")
    }


@C("jersey_length_cm torso_cm")
def volleyball_jersey_length(values: Values) -> CalcResult:
    """Volleyball jersey length share of torso."""
    jersey = values.positive("jersey_length_cm")
    torso = values.positive("torso_cm")
    return "jersey_long" if jersey >= torso else "jersey_short", {
        "jersey_share_pct": pct(jersey, torso)
    }


@C("shorts_length_cm thigh_cm")
def volleyball_shorts_length(values: Values) -> CalcResult:
    """Volleyball shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh * Decimal("0.7") else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("knee_pad_coverage_bp:bp required_bp:bp")
def volleyball_knee_pad(values: Values) -> CalcResult:
    """Knee pad coverage share against dive requirement."""
    coverage = values.integer("knee_pad_coverage_bp")
    required = values.integer("required_bp")
    return "knee_covered" if coverage >= required else "knee_exposed", {
        "margin_bp": coverage - required
    }


@C("shoe_grip required_grip")
def volleyball_shoe_grip(values: Values) -> CalcResult:
    """Court shoe grip coefficient against requirement."""
    grip = values.decimal("shoe_grip")
    required = values.positive("required_grip")
    return "grip_held" if grip >= required else "grip_slips", {
        "margin": v.quantize(grip - required, "0.001")
    }


@C("arm_sleeve_compression_bp:bp required_bp:bp")
def volleyball_arm_sleeve(values: Values) -> CalcResult:
    """Arm sleeve compression against requirement."""
    compression = values.integer("arm_sleeve_compression_bp")
    required = values.integer("required_bp")
    return "compression_held" if compression >= required else "compression_light", {
        "margin_bp": compression - required
    }


@C("sock_height_cm ankle_cm")
def volleyball_sock_height(values: Values) -> CalcResult:
    """Volleyball sock height above the ankle."""
    sock = values.positive("sock_height_cm")
    ankle = values.positive("ankle_cm")
    return "ankle_covered" if sock > ankle else "ankle_exposed", {
        "margin_cm": v.quantize(sock - ankle, "0.1")
    }


@C("kit_weight_g body_weight_kg")
def volleyball_kit_weight(values: Values) -> CalcResult:
    """Volleyball kit weight in grams per kilogram of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = kit / body
    return "kit_light" if per_kg <= 8 else "kit_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


@C("warmup_jacket_length_cm torso_cm")
def volleyball_warmup_jacket(values: Values) -> CalcResult:
    """Warm-up jacket length share of torso."""
    jacket = values.positive("warmup_jacket_length_cm")
    torso = values.positive("torso_cm")
    return "jacket_long" if jacket >= torso else "jacket_short", {
        "jacket_share_pct": pct(jacket, torso)
    }


@C("shoe_grip required_grip")
def squash_shoe_grip(values: Values) -> CalcResult:
    """Court shoe grip coefficient against requirement."""
    grip = values.decimal("shoe_grip")
    required = values.positive("required_grip")
    return "grip_held" if grip >= required else "grip_slips", {
        "margin": v.quantize(grip - required, "0.001")
    }


@C("eye_guard_coverage_bp:bp required_bp:bp")
def squash_eye_guard(values: Values) -> CalcResult:
    """Eye guard coverage share against requirement."""
    coverage = values.integer("eye_guard_coverage_bp")
    required = values.integer("required_bp")
    return "eyes_covered" if coverage >= required else "eyes_exposed", {
        "margin_bp": coverage - required
    }


@C("shirt_weight_g body_weight_kg")
def squash_shirt_weight(values: Values) -> CalcResult:
    """Squash shirt weight in grams per kilogram of body weight."""
    shirt = values.positive("shirt_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = shirt / body
    return "shirt_light" if per_kg <= 2 else "shirt_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


@C("shorts_length_cm thigh_cm")
def squash_shorts_length(values: Values) -> CalcResult:
    """Squash shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh * Decimal("0.8") else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("wristband_absorbency_ml sweat_ml")
def squash_wristband(values: Values) -> CalcResult:
    """Wristband absorbency against match sweat volume."""
    absorbency = values.positive("wristband_absorbency_ml")
    sweat = values.positive("sweat_ml")
    return "wristband_holds" if absorbency >= sweat else "wristband_saturated", {
        "margin_ml": v.quantize(absorbency - sweat, "0.1")
    }


@C("sock_cushion_mm court_hours")
def squash_sock_cushion(values: Values) -> CalcResult:
    """Sock cushioning thickness against court hours."""
    cushion = values.positive("sock_cushion_mm")
    hours = values.positive("court_hours")
    return "cushion_held" if cushion >= 3 or hours <= 2 else "cushion_thin", {
        "mm_per_hour": v.quantize(cushion / hours, "0.01")
    }


@C("headband_absorbency_ml sweat_ml")
def squash_headband(values: Values) -> CalcResult:
    """Headband absorbency against match sweat volume."""
    absorbency = values.positive("headband_absorbency_ml")
    sweat = values.positive("sweat_ml")
    return "headband_holds" if absorbency >= sweat else "headband_saturated", {
        "margin_ml": v.quantize(absorbency - sweat, "0.1")
    }


@C("kit_weight_g body_weight_kg")
def squash_kit_weight(values: Values) -> CalcResult:
    """Squash kit weight in grams per kilogram of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = kit / body
    return "kit_light" if per_kg <= 6 else "kit_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


COURT_KIT_CALCS: tuple[Calc, ...] = C.calcs
