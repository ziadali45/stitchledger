"""Field and ring safety arithmetic split from safety models."""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("quality")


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


C.pairs(
    "hunting-camo-scale|camo_pattern_scale_cm distance_m|positive,positive|"
    "camo_macro camo_micro a>=10|scale_per_metre ratio 0.001|"
    "Camouflage pattern scale against engagement distance.",
    "boxing-shorts-length|shorts_length_cm thigh_cm|positive,positive|"
    "shorts_classic shorts_short a>=b|shorts_share_pct pct -|"
    "Boxing shorts length proportion of thigh.",
    "boxing-boot-height|boot_height_cm ankle_cm|positive,positive|"
    "ankle_supported ankle_exposed a>b|margin_cm diff 0.1|"
    "Boxing boot height above the ankle.",
    "cricket-helmet-grille|helmet_grille_gap_mm ball_diameter_mm|positive,positive|"
    "ball_excluded ball_enters a<b|gap_share_pct pct -|"
    "Helmet grille gap against ball diameter exclusion.",
    "cricket-trouser-length|trouser_length_cm leg_cm|positive,positive|"
    "trouser_full trouser_short a>=b|coverage_pct pct -|"
    "Cricket trouser length coverage of the leg.",
    "hockey-face-mask|face_mask_gap_mm ball_diameter_mm|positive,positive|"
    "ball_excluded ball_enters a<b|gap_share_pct pct -|"
    "Face mask gap against ball diameter exclusion.",
)


C.models(
    "hunting-boot-insulation|boot_insulation_gsm:i temperature_c:s|"
    "gsm:positive_int:boot_insulation_gsm,temp:decimal:temperature_c|-|boots_warm boots_cold "
    "gsm >= 400 or temp >= 0|gsm=gsm|Hunting boot insulation against temperature class..",
    "hunting-shell-pockets|jacket_pocket_count:i shells:i|"
    "pockets:positive_int:jacket_pocket_count,shells:positive_int:shells|-|shells_carried "
    "shells_short pockets * 10 >= shells|shells_per_pocket=v.quantize(Decimal(shells) / "
    "pockets, '0.01')|Shell pocket provision against shells carried..",
    "hunting-trigger-glove|glove_trigger_finger_mm required_mm|"
    "thickness:positive:glove_trigger_finger_mm,required:positive:required_mm|-|"
    "trigger_feel_held trigger_numb thickness <= required|margin_mm=v.quantize(required - "
    "thickness, '0.01')|Trigger finger glove thickness against feel requirement..",
    "hunting-pack-load|pack_volume_litres load_kg|volume:positive:pack_volume_litres,"
    "load:positive:load_kg|-|pack_heavy pack_standard load > 15|kg_per_litre=v.quantize(load / "
    "volume, '0.001')|Hunting pack load density against carry comfort..",
    "hunting-quiet-fabric|quiet_fabric_db limit_db|noise:decimal:quiet_fabric_db,"
    "limit:positive:limit_db|-|fabric_quiet fabric_noisy noise <= limit|"
    "margin_db=v.quantize(limit - noise, '0.1')|Fabric noise level against quiet requirement..",
    "boxing-hand-wrap|hand_wrap_length_m hand_circumference_cm|"
    "wrap:positive:hand_wrap_length_m,hand:positive:hand_circumference_cm|wraps=wrap * 100 / "
    "hand|wrap_ample wrap_short wraps >= 20|wraps=v.quantize(wraps, '0.1')|Hand wrap length in "
    "wraps around the hand..",
    "cricket-spike-density|spike_count:i sole_area_cm2|spikes:positive_int:spike_count,"
    "sole:positive:sole_area_cm2|density=spikes * 100 / sole|traction_held traction_sparse "
    "density >= 6|spikes_per_100cm2=v.quantize(density, '0.01')|Cricket shoe spike density "
    "over the sole..",
    "hockey-stud-density|shoe_stud_count:i sole_area_cm2|studs:positive_int:shoe_stud_count,"
    "sole:positive:sole_area_cm2|density=studs * 100 / sole|traction_held traction_sparse "
    "density >= 8|studs_per_100cm2=v.quantize(density, '0.01')|Hockey shoe stud density over "
    "the sole..",
)

FIELD_SAFETY_CALCS: tuple[Calc, ...] = C.calcs
