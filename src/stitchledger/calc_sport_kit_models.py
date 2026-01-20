"""Sport-kit arithmetic: archery, football, basketball, rugby, golf.

Kit calculators state coverage, weight and grip margins for sport
garments from measured garment and body dimensions, so a kit spec
can be checked against the wearer before bulk cutting.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

SPORT_KIT_CALCS = model_rows("production",
    "archery-arm-guard|arm_guard_length_cm forearm_cm|"
    "a:positive:arm_guard_length_cm,b:positive:forearm_cm|-|"
    "forearm_covered forearm_exposed a>=b*0.7|coverage_pct=pct(a, b)|"
    "Arm guard coverage of the forearm against string slap.",
    "football-shorts-length|shorts_length_cm thigh_cm|"
    "a:positive:shorts_length_cm,b:positive:thigh_cm|-|shorts_classic shorts_short a>=b*0.8|"
    "shorts_share_pct=pct(a, b)|Football shorts length proportion of thigh.",
    "football-sock-height|sock_height_cm shin_cm|"
    "a:positive:sock_height_cm,b:positive:shin_cm|-|shin_covered shin_exposed a>=b*1|"
    "coverage_pct=pct(a, b)|Football sock height coverage of the shin.",
    "football-shin-pad|shin_pad_length_cm shin_cm|"
    "a:positive:shin_pad_length_cm,b:positive:shin_cm|-|pad_covered pad_short a>=b*0.7|"
    "coverage_pct=pct(a, b)|Shin pad length coverage of the shin bone.",
    "basketball-warmup-pants|warmup_pants_length_cm leg_cm|"
    "a:positive:warmup_pants_length_cm,b:positive:leg_cm|-|pants_full pants_short a>=b*1|"
    "coverage_pct=pct(a, b)|Warm-up pants length coverage of the leg.",
    "rugby-shorts-length|shorts_length_cm thigh_cm|"
    "a:positive:shorts_length_cm,b:positive:thigh_cm|-|shorts_classic shorts_short a>=b*0.8|"
    "shorts_share_pct=pct(a, b)|Rugby shorts length proportion of thigh.",
    "rugby-sock-height|sock_height_cm shin_cm|a:positive:sock_height_cm,b:positive:shin_cm|-|"
    "shin_covered shin_exposed a>=b*1|coverage_pct=pct(a, b)|"
    "Rugby sock height coverage of the shin.",
    "golf-polo-length|polo_shirt_length_cm torso_cm|"
    "a:positive:polo_shirt_length_cm,b:positive:torso_cm|-|polo_tucked polo_rides_up a>=b*1|"
    "polo_share_pct=pct(a, b)|Golf polo length share of torso for tuck retention.",
    "golf-shorts-length|shorts_length_cm thigh_cm|"
    "a:positive:shorts_length_cm,b:positive:thigh_cm|-|shorts_classic shorts_short a>=b*0.9|"
    "shorts_share_pct=pct(a, b)|Golf shorts length proportion of thigh.",
    "archery-chest-guard|chest_guard_coverage_bp:bp required_bp:bp|"
    "a:integer+dec:chest_guard_coverage_bp,b:integer+dec:required_bp|-|"
    "chest_covered chest_exposed a>=b|margin_bp=a - b|"
    "Chest guard coverage share against string clearance.",
    "archery-sleeve-clearance|sleeve_tightness_bp:bp required_bp:bp|"
    "a:integer+dec:sleeve_tightness_bp,b:integer+dec:required_bp|-|"
    "sleeve_clear sleeve_catches a>=b|margin_bp=a - b|"
    "Bow arm sleeve tightness for string clearance.",
    "basketball-compression-tights|compression_tights_bp:bp required_bp:bp|"
    "a:integer+dec:compression_tights_bp,b:integer+dec:required_bp|-|"
    "compression_held compression_light a>=b|margin_bp=a - b|"
    "Compression tights level against requirement.",
    "basketball-shooting-sleeve|shooting_sleeve_compression_bp:bp required_bp:bp|"
    "a:integer+dec:shooting_sleeve_compression_bp,b:integer+dec:required_bp|-|"
    "sleeve_held sleeve_light a>=b|margin_bp=a - b|"
    "Shooting sleeve compression against requirement.",
    "rugby-jersey-tightness|jersey_tightness_bp:bp required_bp:bp|"
    "a:integer+dec:jersey_tightness_bp,b:integer+dec:required_bp|-|"
    "jersey_held jersey_grabbed a>=b|margin_bp=a - b|"
    "Rugby jersey tightness against tackle-grab resistance.",
    "rugby-scrum-cap|scrum_cap_coverage_bp:bp required_bp:bp|"
    "a:integer+dec:scrum_cap_coverage_bp,b:integer+dec:required_bp|-|cap_held cap_gap a>=b|"
    "margin_bp=a - b|Scrum cap coverage share against requirement.",
    "archery-bow-sling|bow_sling_length_cm wrist_cm|"
    "a:positive:bow_sling_length_cm,b:positive:wrist_cm|-|sling_retains sling_tight a>=b|"
    "margin_cm=v.quantize(a - b, '0.1')|Bow sling length against wrist circumference.",
    "football-number-height|shirt_number_height_cm required_cm|"
    "a:positive:shirt_number_height_cm,b:positive:required_cm|-|"
    "number_visible number_small a>=b|margin_cm=v.quantize(a - b, '0.1')|"
    "Shirt number height against visibility requirement.",
    "football-goalkeeper-glove|goalkeeper_glove_size_cm hand_cm|"
    "a:positive:goalkeeper_glove_size_cm,b:positive:hand_cm|-|glove_fits glove_tight a>=b|"
    "ease_cm=v.quantize(a - b, '0.1')|Goalkeeper glove length ease over the hand.",
    "basketball-headband|headband_absorbency_ml sweat_ml|"
    "a:positive:headband_absorbency_ml,b:positive:sweat_ml|-|"
    "headband_holds headband_saturated a>=b|margin_ml=v.quantize(a - b, '0.1')|"
    "Headband absorbency against game sweat volume.",
    "rugby-shoulder-pad|shoulder_pad_thickness_mm required_mm|"
    "a:positive:shoulder_pad_thickness_mm,b:positive:required_mm|-|pad_held pad_thin a>=b|"
    "margin_mm=v.quantize(a - b, '0.01')|Shoulder pad thickness against impact requirement.",
    "golf-rain-jacket|rain_jacket_head_mm required_mm|"
    "a:positive:rain_jacket_head_mm,b:positive:required_mm|-|rain_held rain_leaks a>=b|"
    "margin_mm=v.quantize(a - b, '1')|Golf rain jacket waterproof head against requirement.",
    "basketball-kit-weight|kit_weight_g body_weight_kg|"
    "a:positive:kit_weight_g,b:positive:body_weight_kg|-|kit_light kit_heavy a<=b*10|"
    "g_per_kg=v.quantize(a / b, '0.01')|"
    "Basketball kit weight in grams per kilogram of body weight.",
    "golf-sweater-weight|sweater_weight_g body_weight_kg|"
    "a:positive:sweater_weight_g,b:positive:body_weight_kg|-|"
    "sweater_light sweater_heavy a<=b*8|g_per_kg=v.quantize(a / b, '0.01')|"
    "Golf sweater weight in grams per kilogram of body weight.",
    "archery-finger-tab|finger_tab_thickness_mm draw_weight_kg|"
    "a:positive:finger_tab_thickness_mm,b:positive:draw_weight_kg|-|"
    "tab_protects tab_thin a*10>=b|mm_per_kg=v.quantize(a / b, '0.001')|"
    "Finger tab thickness against draw weight protection.",
    "archery-quiver-capacity|quiver_capacity:i arrows:i|"
    "a:positive_int+dec:quiver_capacity,b:positive_int+dec:arrows|-|"
    "arrows_carried arrows_short a>=b|margin=a - b|Quiver capacity against arrows carried.",
    "archery-hat-brim|hat_brim_cm face_width_cm|"
    "a:positive:hat_brim_cm,b:positive:face_width_cm|-|brim_shades brim_narrow a>=b/2|"
    "brim_ratio=v.quantize(a / b, '0.001')|"
    "Archery hat brim shade without string interference.",
    "archery-stance-grip|shoe_grip required_grip|"
    "a:decimal:shoe_grip,b:positive:required_grip|-|stance_held stance_slips a>=b|"
    "margin=v.quantize(a - b, '0.001')|Stance shoe grip coefficient against requirement.",
    "football-training-bibs|training_bib_count:i squad_size:i|"
    "a:positive_int+dec:training_bib_count,b:positive_int+dec:squad_size|-|"
    "bibs_ample bibs_short a>=b|margin=a - b|Training bib provision against squad size.",
    "basketball-jersey-length|jersey_length_cm torso_cm|"
    "a:positive:jersey_length_cm,b:positive:torso_cm|-|jersey_long jersey_short a>=b|"
    "jersey_share_pct=pct(a, b)|Basketball jersey length share of torso.",
    "basketball-shorts-length|shorts_length_cm thigh_cm|"
    "a:positive:shorts_length_cm,b:positive:thigh_cm|-|shorts_classic shorts_short a>=b|"
    "shorts_share_pct=pct(a, b)|Basketball shorts length proportion of thigh.",
    "basketball-shoe-ankle|shoe_ankle_height_cm ankle_cm|"
    "a:positive:shoe_ankle_height_cm,b:positive:ankle_cm|-|ankle_supported ankle_low a>b|"
    "margin_cm=v.quantize(a - b, '0.1')|High-top shoe height above the ankle.",
    "golf-trouser-break|trouser_break_cm inseam_cm|"
    "a:decimal:trouser_break_cm,b:positive:inseam_cm|-|break_classic break_short a>=2|"
    "break_share_pct=pct(a, b)|Golf trouser break over the shoe as inseam share.",
    "golf-cap-brim|cap_brim_cm face_width_cm|a:positive:cap_brim_cm,b:positive:face_width_cm|"
    "-|brim_shades brim_narrow a>=b/2|brim_ratio=v.quantize(a / b, '0.001')|"
    "Golf cap brim shade proportion.",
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

COURT_KIT_CALCS = model_rows("production",
    "baseball-pants-length|pants_length_cm leg_cm|"
    "a:positive:pants_length_cm,b:positive:leg_cm|-|pants_full pants_knicker a>=b*1|"
    "coverage_pct=pct(a, b)|Baseball pants length coverage of the leg.",
    "volleyball-shorts-length|shorts_length_cm thigh_cm|"
    "a:positive:shorts_length_cm,b:positive:thigh_cm|-|shorts_classic shorts_short a>=b*0.7|"
    "shorts_share_pct=pct(a, b)|Volleyball shorts length proportion of thigh.",
    "squash-shorts-length|shorts_length_cm thigh_cm|"
    "a:positive:shorts_length_cm,b:positive:thigh_cm|-|shorts_classic shorts_short a>=b*0.8|"
    "shorts_share_pct=pct(a, b)|Squash shorts length proportion of thigh.",
    "baseball-batting-glove|batting_glove_thickness_mm required_mm|"
    "a:positive:batting_glove_thickness_mm,b:positive:required_mm|-|grip_held grip_thin a>=b|"
    "margin_mm=v.quantize(a - b, '0.01')|Batting glove thickness against grip requirement.",
    "baseball-sliding-short|sliding_short_padding_mm required_mm|"
    "a:positive:sliding_short_padding_mm,b:positive:required_mm|-|"
    "slide_protected slide_exposed a>=b|margin_mm=v.quantize(a - b, '0.01')|"
    "Sliding short padding against abrasion requirement.",
    "squash-wristband|wristband_absorbency_ml sweat_ml|"
    "a:positive:wristband_absorbency_ml,b:positive:sweat_ml|-|"
    "wristband_holds wristband_saturated a>=b|margin_ml=v.quantize(a - b, '0.1')|"
    "Wristband absorbency against match sweat volume.",
    "squash-headband|headband_absorbency_ml sweat_ml|"
    "a:positive:headband_absorbency_ml,b:positive:sweat_ml|-|"
    "headband_holds headband_saturated a>=b|margin_ml=v.quantize(a - b, '0.1')|"
    "Headband absorbency against match sweat volume.",
    "baseball-undershirt-weight|undershirt_weight_g body_weight_kg|"
    "a:positive:undershirt_weight_g,b:positive:body_weight_kg|-|"
    "shirt_light shirt_heavy a<=b*3|g_per_kg=v.quantize(a / b, '0.01')|"
    "Undershirt weight in grams per kilogram of body weight.",
    "volleyball-kit-weight|kit_weight_g body_weight_kg|"
    "a:positive:kit_weight_g,b:positive:body_weight_kg|-|kit_light kit_heavy a<=b*8|"
    "g_per_kg=v.quantize(a / b, '0.01')|"
    "Volleyball kit weight in grams per kilogram of body weight.",
    "squash-shirt-weight|shirt_weight_g body_weight_kg|"
    "a:positive:shirt_weight_g,b:positive:body_weight_kg|-|shirt_light shirt_heavy a<=b*2|"
    "g_per_kg=v.quantize(a / b, '0.01')|"
    "Squash shirt weight in grams per kilogram of body weight.",
    "squash-kit-weight|kit_weight_g body_weight_kg|"
    "a:positive:kit_weight_g,b:positive:body_weight_kg|-|kit_light kit_heavy a<=b*6|"
    "g_per_kg=v.quantize(a / b, '0.01')|"
    "Squash kit weight in grams per kilogram of body weight.",
    "volleyball-knee-pad|knee_pad_coverage_bp:bp required_bp:bp|"
    "a:integer+dec:knee_pad_coverage_bp,b:integer+dec:required_bp|-|"
    "knee_covered knee_exposed a>=b|margin_bp=a - b|"
    "Knee pad coverage share against dive requirement.",
    "volleyball-arm-sleeve|arm_sleeve_compression_bp:bp required_bp:bp|"
    "a:integer+dec:arm_sleeve_compression_bp,b:integer+dec:required_bp|-|"
    "compression_held compression_light a>=b|margin_bp=a - b|"
    "Arm sleeve compression against requirement.",
    "squash-eye-guard|eye_guard_coverage_bp:bp required_bp:bp|"
    "a:integer+dec:eye_guard_coverage_bp,b:integer+dec:required_bp|-|"
    "eyes_covered eyes_exposed a>=b|margin_bp=a - b|"
    "Eye guard coverage share against requirement.",
    "baseball-jersey-length|jersey_length_cm torso_cm|"
    "a:positive:jersey_length_cm,b:positive:torso_cm|-|jersey_tucked jersey_short a>=b|"
    "jersey_share_pct=pct(a, b)|Baseball jersey length share of torso.",
    "baseball-cap-brim|cap_brim_cm face_width_cm|"
    "a:positive:cap_brim_cm,b:positive:face_width_cm|-|brim_shades brim_narrow a>=b/2|"
    "brim_ratio=v.quantize(a / b, '0.001')|Baseball cap brim shade proportion.",
    "baseball-belt-length|belt_length_cm waist_cm|"
    "a:positive:belt_length_cm,b:positive:waist_cm|-|belt_fits belt_short a>=b+10|"
    "ease_cm=v.quantize(a - b, '0.1')|Baseball belt length ease over the waist.",
    "volleyball-jersey-length|jersey_length_cm torso_cm|"
    "a:positive:jersey_length_cm,b:positive:torso_cm|-|jersey_long jersey_short a>=b|"
    "jersey_share_pct=pct(a, b)|Volleyball jersey length share of torso.",
    "volleyball-shoe-grip|shoe_grip required_grip|"
    "a:decimal:shoe_grip,b:positive:required_grip|-|grip_held grip_slips a>=b|"
    "margin=v.quantize(a - b, '0.001')|Court shoe grip coefficient against requirement.",
    "volleyball-sock-height|sock_height_cm ankle_cm|"
    "a:positive:sock_height_cm,b:positive:ankle_cm|-|ankle_covered ankle_exposed a>b|"
    "margin_cm=v.quantize(a - b, '0.1')|Volleyball sock height above the ankle.",
    "volleyball-warmup-jacket|warmup_jacket_length_cm torso_cm|"
    "a:positive:warmup_jacket_length_cm,b:positive:torso_cm|-|jacket_long jacket_short a>=b|"
    "jacket_share_pct=pct(a, b)|Warm-up jacket length share of torso.",
    "squash-shoe-grip|shoe_grip required_grip|a:decimal:shoe_grip,b:positive:required_grip|-|"
    "grip_held grip_slips a>=b|margin=v.quantize(a - b, '0.001')|"
    "Court shoe grip coefficient against requirement.",
    "baseball-cleat-density|cleat_count:i sole_area_cm2|cleats:positive_int:cleat_count,"
    "sole:positive:sole_area_cm2|density=cleats * 100 / sole|traction_held traction_sparse "
    "density >= 7|cleats_per_100cm2=v.quantize(density, '0.01')|Baseball cleat density over "
    "the sole..",
    "squash-sock-cushion|sock_cushion_mm court_hours|cushion:positive:sock_cushion_mm,"
    "hours:positive:court_hours|-|cushion_held cushion_thin cushion >= 3 or hours <= 2|"
    "mm_per_hour=v.quantize(cushion / hours, '0.01')|Sock cushioning thickness against court "
    "hours..",
)
