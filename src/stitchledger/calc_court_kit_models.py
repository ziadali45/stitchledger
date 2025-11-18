"""Court and field kit arithmetic: baseball, volleyball, squash.

Kit calculators state coverage, weight and grip margins for court
and field garments from measured garment and body dimensions.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("production")


C.pairs(
    "baseball-pants-length|pants_length_cm leg_cm|positive,positive|"
    "pants_full pants_knicker a>=b*1|coverage_pct pct -|"
    "Baseball pants length coverage of the leg.",
    "volleyball-shorts-length|shorts_length_cm thigh_cm|positive,positive|"
    "shorts_classic shorts_short a>=b*0.7|shorts_share_pct pct -|"
    "Volleyball shorts length proportion of thigh.",
    "squash-shorts-length|shorts_length_cm thigh_cm|positive,positive|"
    "shorts_classic shorts_short a>=b*0.8|shorts_share_pct pct -|"
    "Squash shorts length proportion of thigh.",
    "baseball-batting-glove|batting_glove_thickness_mm required_mm|positive,positive|"
    "grip_held grip_thin a>=b|margin_mm diff 0.01|"
    "Batting glove thickness against grip requirement.",
    "baseball-sliding-short|sliding_short_padding_mm required_mm|positive,positive|"
    "slide_protected slide_exposed a>=b|margin_mm diff 0.01|"
    "Sliding short padding against abrasion requirement.",
    "squash-wristband|wristband_absorbency_ml sweat_ml|positive,positive|"
    "wristband_holds wristband_saturated a>=b|margin_ml diff 0.1|"
    "Wristband absorbency against match sweat volume.",
    "squash-headband|headband_absorbency_ml sweat_ml|positive,positive|"
    "headband_holds headband_saturated a>=b|margin_ml diff 0.1|"
    "Headband absorbency against match sweat volume.",
    "baseball-undershirt-weight|undershirt_weight_g body_weight_kg|positive,positive|"
    "shirt_light shirt_heavy a<=b*3|g_per_kg ratio 0.01|"
    "Undershirt weight in grams per kilogram of body weight.",
    "volleyball-kit-weight|kit_weight_g body_weight_kg|positive,positive|"
    "kit_light kit_heavy a<=b*8|g_per_kg ratio 0.01|"
    "Volleyball kit weight in grams per kilogram of body weight.",
    "squash-shirt-weight|shirt_weight_g body_weight_kg|positive,positive|"
    "shirt_light shirt_heavy a<=b*2|g_per_kg ratio 0.01|"
    "Squash shirt weight in grams per kilogram of body weight.",
    "squash-kit-weight|kit_weight_g body_weight_kg|positive,positive|"
    "kit_light kit_heavy a<=b*6|g_per_kg ratio 0.01|"
    "Squash kit weight in grams per kilogram of body weight.",
    "volleyball-knee-pad|knee_pad_coverage_bp:bp required_bp:bp|integer,integer|"
    "knee_covered knee_exposed a>=b|margin_bp diff -|"
    "Knee pad coverage share against dive requirement.",
    "volleyball-arm-sleeve|arm_sleeve_compression_bp:bp required_bp:bp|integer,integer|"
    "compression_held compression_light a>=b|margin_bp diff -|"
    "Arm sleeve compression against requirement.",
    "squash-eye-guard|eye_guard_coverage_bp:bp required_bp:bp|integer,integer|"
    "eyes_covered eyes_exposed a>=b|margin_bp diff -|"
    "Eye guard coverage share against requirement.",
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


C.models(
    "baseball-cleat-density|cleat_count:i sole_area_cm2|cleats:positive_int:cleat_count,"
    "sole:positive:sole_area_cm2|density=cleats * 100 / sole|traction_held traction_sparse "
    "density >= 7|cleats_per_100cm2=v.quantize(density, '0.01')|Baseball cleat density over "
    "the sole..",
    "squash-sock-cushion|sock_cushion_mm court_hours|cushion:positive:sock_cushion_mm,"
    "hours:positive:court_hours|-|cushion_held cushion_thin cushion >= 3 or hours <= 2|"
    "mm_per_hour=v.quantize(cushion / hours, '0.01')|Sock cushioning thickness against court "
    "hours..",
)

COURT_KIT_CALCS: tuple[Calc, ...] = C.calcs
