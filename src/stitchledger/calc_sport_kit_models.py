"""Sport-kit arithmetic: archery, football, basketball, rugby, golf.

Kit calculators state coverage, weight and grip margins for sport
garments from measured garment and body dimensions, so a kit spec
can be checked against the wearer before bulk cutting.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("production")


C.pairs(
    "archery-arm-guard|arm_guard_length_cm forearm_cm|positive,positive|"
    "forearm_covered forearm_exposed a>=b*0.7|coverage_pct pct -|"
    "Arm guard coverage of the forearm against string slap.",
    "football-shorts-length|shorts_length_cm thigh_cm|positive,positive|"
    "shorts_classic shorts_short a>=b*0.8|shorts_share_pct pct -|"
    "Football shorts length proportion of thigh.",
    "football-sock-height|sock_height_cm shin_cm|positive,positive|"
    "shin_covered shin_exposed a>=b*1|coverage_pct pct -|"
    "Football sock height coverage of the shin.",
    "football-shin-pad|shin_pad_length_cm shin_cm|positive,positive|"
    "pad_covered pad_short a>=b*0.7|coverage_pct pct -|"
    "Shin pad length coverage of the shin bone.",
    "basketball-warmup-pants|warmup_pants_length_cm leg_cm|positive,positive|"
    "pants_full pants_short a>=b*1|coverage_pct pct -|"
    "Warm-up pants length coverage of the leg.",
    "rugby-shorts-length|shorts_length_cm thigh_cm|positive,positive|"
    "shorts_classic shorts_short a>=b*0.8|shorts_share_pct pct -|"
    "Rugby shorts length proportion of thigh.",
    "rugby-sock-height|sock_height_cm shin_cm|positive,positive|"
    "shin_covered shin_exposed a>=b*1|coverage_pct pct -|"
    "Rugby sock height coverage of the shin.",
    "golf-polo-length|polo_shirt_length_cm torso_cm|positive,positive|"
    "polo_tucked polo_rides_up a>=b*1|polo_share_pct pct -|"
    "Golf polo length share of torso for tuck retention.",
    "golf-shorts-length|shorts_length_cm thigh_cm|positive,positive|"
    "shorts_classic shorts_short a>=b*0.9|shorts_share_pct pct -|"
    "Golf shorts length proportion of thigh.",
    "archery-chest-guard|chest_guard_coverage_bp:bp required_bp:bp|integer,integer|"
    "chest_covered chest_exposed a>=b|margin_bp diff -|"
    "Chest guard coverage share against string clearance.",
    "archery-sleeve-clearance|sleeve_tightness_bp:bp required_bp:bp|integer,integer|"
    "sleeve_clear sleeve_catches a>=b|margin_bp diff -|"
    "Bow arm sleeve tightness for string clearance.",
    "basketball-compression-tights|compression_tights_bp:bp required_bp:bp|integer,integer|"
    "compression_held compression_light a>=b|margin_bp diff -|"
    "Compression tights level against requirement.",
    "basketball-shooting-sleeve|shooting_sleeve_compression_bp:bp required_bp:bp|"
    "integer,integer|sleeve_held sleeve_light a>=b|margin_bp diff -|"
    "Shooting sleeve compression against requirement.",
    "rugby-jersey-tightness|jersey_tightness_bp:bp required_bp:bp|integer,integer|"
    "jersey_held jersey_grabbed a>=b|margin_bp diff -|"
    "Rugby jersey tightness against tackle-grab resistance.",
    "rugby-scrum-cap|scrum_cap_coverage_bp:bp required_bp:bp|integer,integer|"
    "cap_held cap_gap a>=b|margin_bp diff -|Scrum cap coverage share against requirement.",
    "archery-bow-sling|bow_sling_length_cm wrist_cm|positive,positive|"
    "sling_retains sling_tight a>=b|margin_cm diff 0.1|"
    "Bow sling length against wrist circumference.",
    "football-number-height|shirt_number_height_cm required_cm|positive,positive|"
    "number_visible number_small a>=b|margin_cm diff 0.1|"
    "Shirt number height against visibility requirement.",
    "football-goalkeeper-glove|goalkeeper_glove_size_cm hand_cm|positive,positive|"
    "glove_fits glove_tight a>=b|ease_cm diff 0.1|Goalkeeper glove length ease over the hand.",
    "basketball-headband|headband_absorbency_ml sweat_ml|positive,positive|"
    "headband_holds headband_saturated a>=b|margin_ml diff 0.1|"
    "Headband absorbency against game sweat volume.",
    "rugby-shoulder-pad|shoulder_pad_thickness_mm required_mm|positive,positive|"
    "pad_held pad_thin a>=b|margin_mm diff 0.01|"
    "Shoulder pad thickness against impact requirement.",
    "golf-rain-jacket|rain_jacket_head_mm required_mm|positive,positive|"
    "rain_held rain_leaks a>=b|margin_mm diff 1|"
    "Golf rain jacket waterproof head against requirement.",
    "basketball-kit-weight|kit_weight_g body_weight_kg|positive,positive|"
    "kit_light kit_heavy a<=b*10|g_per_kg ratio 0.01|"
    "Basketball kit weight in grams per kilogram of body weight.",
    "golf-sweater-weight|sweater_weight_g body_weight_kg|positive,positive|"
    "sweater_light sweater_heavy a<=b*8|g_per_kg ratio 0.01|"
    "Golf sweater weight in grams per kilogram of body weight.",
    "archery-finger-tab|finger_tab_thickness_mm draw_weight_kg|positive,positive|"
    "tab_protects tab_thin a*10>=b|mm_per_kg ratio 0.001|"
    "Finger tab thickness against draw weight protection.",
    "archery-quiver-capacity|quiver_capacity:i arrows:i|positive_int,positive_int|"
    "arrows_carried arrows_short a>=b|margin diff -|"
    "Quiver capacity against arrows carried.",
    "archery-hat-brim|hat_brim_cm face_width_cm|positive,positive|"
    "brim_shades brim_narrow a>=b/2|brim_ratio ratio 0.001|"
    "Archery hat brim shade without string interference.",
    "archery-stance-grip|shoe_grip required_grip|decimal,positive|"
    "stance_held stance_slips a>=b|margin diff 0.001|"
    "Stance shoe grip coefficient against requirement.",
    "football-training-bibs|training_bib_count:i squad_size:i|positive_int,positive_int|"
    "bibs_ample bibs_short a>=b|margin diff -|"
    "Training bib provision against squad size.",
    "basketball-jersey-length|jersey_length_cm torso_cm|positive,positive|"
    "jersey_long jersey_short a>=b|jersey_share_pct pct -|"
    "Basketball jersey length share of torso.",
    "basketball-shorts-length|shorts_length_cm thigh_cm|positive,positive|"
    "shorts_classic shorts_short a>=b|shorts_share_pct pct -|"
    "Basketball shorts length proportion of thigh.",
    "basketball-shoe-ankle|shoe_ankle_height_cm ankle_cm|positive,positive|"
    "ankle_supported ankle_low a>b|margin_cm diff 0.1|"
    "High-top shoe height above the ankle.",
    "golf-trouser-break|trouser_break_cm inseam_cm|decimal,positive|"
    "break_classic break_short a>=2|break_share_pct pct -|"
    "Golf trouser break over the shoe as inseam share.",
    "golf-cap-brim|cap_brim_cm face_width_cm|positive,positive|"
    "brim_shades brim_narrow a>=b/2|brim_ratio ratio 0.001|"
    "Golf cap brim shade proportion.",
)


C.models(
    "football-stud-length|boot_stud_length_mm pitch_hardness:i|"
    "stud:positive:boot_stud_length_mm,hardness:positive_int:pitch_hardness|-|studs_matched "
    "studs_mismatched (stud >= 15) == (hardness <= 5)|stud_mm=v.quantize(stud, '0.1')|Boot "
    "stud length against pitch hardness class..",
    "football-kit-weight|kit_weight_g body_weight_kg|kit:positive:kit_weight_g,"
    "body:positive:body_weight_kg|share=pct(kit, body * 1000)|kit_light kit_heavy share <= 1|"
    "share_pct=share|Full kit weight share of body weight..",
    "rugby-stud-length|boot_stud_length_mm pitch_hardness:i|stud:positive:boot_stud_length_mm,"
    "hardness:positive_int:pitch_hardness|grip_index=stud * 10 - hardness * 5|studs_matched "
    "studs_mismatched grip_index >= 100|grip_index=v.quantize(grip_index, '0.1')|Rugby boot "
    "stud length against pitch hardness and scrum load..",
    "rugby-mouthguard|mouthguard_thickness_mm required_mm|"
    "thickness:positive:mouthguard_thickness_mm,required:positive:required_mm|layers=thickness "
    "/ required|mouthguard_held mouthguard_thin layers >= Decimal('1.2')|"
    "layer_ratio=v.quantize(layers, '0.001')|Rugby mouthguard double-layer thickness against "
    "requirement..",
    "rugby-kit-weight|kit_weight_g body_weight_kg|kit:positive:kit_weight_g,"
    "body:positive:body_weight_kg|share=pct(kit, body * 1000)|kit_light kit_heavy share <= "
    "Decimal('1.2')|kit_share_pct=share|Rugby kit weight including pads as share of body "
    "weight..",
    "golf-spike-density|spike_count:i sole_area_cm2|spikes:positive_int:spike_count,"
    "sole:positive:sole_area_cm2|density=spikes * 100 / sole|traction_held traction_sparse "
    "density >= 8|spikes_per_100cm2=v.quantize(density, '0.01')|Golf shoe spike density over "
    "the sole..",
    "golf-glove-thickness|glove_thickness_mm grip_diameter_mm|"
    "thickness:positive:glove_thickness_mm,grip:positive:grip_diameter_mm|-|feel_held "
    "feel_dulled thickness <= Decimal('0.6')|thickness_share_pct=pct(thickness, grip)|Golf "
    "glove thickness against grip diameter feel..",
)

SPORT_KIT_CALCS: tuple[Calc, ...] = C.calcs
