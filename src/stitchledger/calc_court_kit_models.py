"""Court and field kit arithmetic: baseball, volleyball, squash.

Kit calculators state coverage, weight and grip margins for court
and field garments from measured garment and body dimensions.
"""

from __future__ import annotations

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped

C = grouped("production")


@C("cleat_count:i sole_area_cm2")
def baseball_cleat_density(values: Values) -> CalcResult:
    """Baseball cleat density over the sole."""
    cleats = values.positive_int("cleat_count")
    sole = values.positive("sole_area_cm2")
    density = cleats * 100 / sole
    return "traction_held" if density >= 7 else "traction_sparse", {
        "cleats_per_100cm2": v.quantize(density, "0.01")
    }


@C("sock_cushion_mm court_hours")
def squash_sock_cushion(values: Values) -> CalcResult:
    """Sock cushioning thickness against court hours."""
    cushion = values.positive("sock_cushion_mm")
    hours = values.positive("court_hours")
    return "cushion_held" if cushion >= 3 or hours <= 2 else "cushion_thin", {
        "mm_per_hour": v.quantize(cushion / hours, "0.01")
    }


C.shares(
    "baseball-pants-length|pants_length_cm leg_cm|"
    "1|pants_full|pants_knicker|coverage_pct|"
    "Baseball pants length coverage of the leg.",
    "volleyball-shorts-length|shorts_length_cm thigh_cm|"
    "0.7|shorts_classic|shorts_short|shorts_share_pct|"
    "Volleyball shorts length proportion of thigh.",
    "squash-shorts-length|shorts_length_cm thigh_cm|"
    "0.8|shorts_classic|shorts_short|shorts_share_pct|"
    "Squash shorts length proportion of thigh.",
)


C.margins(
    "baseball-batting-glove|batting_glove_thickness_mm required_mm|"
    "grip_held|grip_thin|margin_mm|0.01|"
    "Batting glove thickness against grip requirement.",
    "baseball-sliding-short|sliding_short_padding_mm required_mm|"
    "slide_protected|slide_exposed|margin_mm|0.01|"
    "Sliding short padding against abrasion requirement.",
    "squash-wristband|wristband_absorbency_ml sweat_ml|"
    "wristband_holds|wristband_saturated|margin_ml|0.1|"
    "Wristband absorbency against match sweat volume.",
    "squash-headband|headband_absorbency_ml sweat_ml|"
    "headband_holds|headband_saturated|margin_ml|0.1|"
    "Headband absorbency against match sweat volume.",
)


C.per_kgs(
    "baseball-undershirt-weight|undershirt_weight_g body_weight_kg|"
    "3|shirt_light|shirt_heavy|"
    "Undershirt weight in grams per kilogram of body weight.",
    "volleyball-kit-weight|kit_weight_g body_weight_kg|"
    "8|kit_light|kit_heavy|"
    "Volleyball kit weight in grams per kilogram of body weight.",
    "squash-shirt-weight|shirt_weight_g body_weight_kg|"
    "2|shirt_light|shirt_heavy|"
    "Squash shirt weight in grams per kilogram of body weight.",
    "squash-kit-weight|kit_weight_g body_weight_kg|"
    "6|kit_light|kit_heavy|"
    "Squash kit weight in grams per kilogram of body weight.",
)


C.bps(
    "volleyball-knee-pad|knee_pad_coverage_bp:bp required_bp:bp|"
    "knee_covered|knee_exposed|"
    "Knee pad coverage share against dive requirement.",
    "volleyball-arm-sleeve|arm_sleeve_compression_bp:bp required_bp:bp|"
    "compression_held|compression_light|"
    "Arm sleeve compression against requirement.",
    "squash-eye-guard|eye_guard_coverage_bp:bp required_bp:bp|"
    "eyes_covered|eyes_exposed|"
    "Eye guard coverage share against requirement.",
)


C.pairs(
    "baseball-jersey-length|jersey_length_cm torso_cm|positive,positive|"
    "jersey_tucked jersey_short a>=b|jersey_share_pct pct -|"
    "Baseball jersey length share of torso.",
    "baseball-cap-brim|cap_brim_cm face_width_cm|positive,positive|"
    "brim_shades brim_narrow a>=b/2|brim_ratio ratio 0.001|"
    "Baseball cap brim shade proportion.",
    "baseball-belt-length|belt_length_cm waist_cm|positive,positive|"
    "belt_fits belt_short a>=b+10|ease_cm diff 0.1|"
    "Baseball belt length ease over the waist.",
    "volleyball-jersey-length|jersey_length_cm torso_cm|positive,positive|"
    "jersey_long jersey_short a>=b|jersey_share_pct pct -|"
    "Volleyball jersey length share of torso.",
    "volleyball-shoe-grip|shoe_grip required_grip|decimal,positive|grip_held grip_slips a>=b|"
    "margin diff 0.001|"
    "Court shoe grip coefficient against requirement.",
    "volleyball-sock-height|sock_height_cm ankle_cm|positive,positive|"
    "ankle_covered ankle_exposed a>b|margin_cm diff 0.1|"
    "Volleyball sock height above the ankle.",
    "volleyball-warmup-jacket|warmup_jacket_length_cm torso_cm|positive,positive|"
    "jacket_long jacket_short a>=b|jacket_share_pct pct -|"
    "Warm-up jacket length share of torso.",
    "squash-shoe-grip|shoe_grip required_grip|decimal,positive|grip_held grip_slips a>=b|"
    "margin diff 0.001|"
    "Court shoe grip coefficient against requirement.",
)

COURT_KIT_CALCS: tuple[Calc, ...] = C.calcs
