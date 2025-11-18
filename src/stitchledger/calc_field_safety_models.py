"""Field and ring safety arithmetic split from safety models."""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("quality")


C.models(
    "hunting-blaze-orange|blaze_orange_bp:bp required_bp:bp|"
    "a:integer+dec:blaze_orange_bp,b:integer+dec:required_bp|-|visible_held visible_low a>=b|"
    "margin_bp=a - b|Blaze orange coverage share against visibility requirement.",
    "hunting-scent-control|scent_control_bp:bp required_bp:bp|"
    "a:integer+dec:scent_control_bp,b:integer+dec:required_bp|-|"
    "scent_held scent_detectable a>=b|margin_bp=a - b|"
    "Scent control treatment share against requirement.",
    "boxing-headguard|headguard_coverage_bp:bp required_bp:bp|"
    "a:integer+dec:headguard_coverage_bp,b:integer+dec:required_bp|-|"
    "headguard_held headguard_gap a>=b|margin_bp=a - b|"
    "Headguard coverage share against sparring requirement.",
    "boxing-groin-guard|groin_guard_coverage_bp:bp required_bp:bp|"
    "a:integer+dec:groin_guard_coverage_bp,b:integer+dec:required_bp|-|"
    "guard_held guard_gap a>=b|margin_bp=a - b|"
    "Groin guard coverage share against requirement.",
    "cricket-abdominal-guard|box_coverage_bp:bp required_bp:bp|"
    "a:integer+dec:box_coverage_bp,b:integer+dec:required_bp|-|guard_held guard_gap a>=b|"
    "margin_bp=a - b|Abdominal guard coverage share against requirement.",
    "cricket-thigh-pad|thigh_pad_coverage_bp:bp required_bp:bp|"
    "a:integer+dec:thigh_pad_coverage_bp,b:integer+dec:required_bp|-|"
    "thigh_covered thigh_exposed a>=b|margin_bp=a - b|"
    "Thigh pad coverage share against requirement.",
    "boxing-glove-weight|glove_weight_oz required_oz|"
    "a:positive:glove_weight_oz,b:positive:required_oz|-|glove_class_held glove_light a>=b|"
    "margin_oz=v.quantize(a - b, '0.1')|Boxing glove weight against the bout requirement.",
    "boxing-mouthguard|mouthguard_thickness_mm required_mm|"
    "a:positive:mouthguard_thickness_mm,b:positive:required_mm|-|"
    "mouthguard_held mouthguard_thin a>=b|margin_mm=v.quantize(a - b, '0.01')|"
    "Mouthguard thickness against impact requirement.",
    "cricket-glove-padding|glove_padding_mm required_mm|"
    "a:positive:glove_padding_mm,b:positive:required_mm|-|padding_held padding_thin a>=b|"
    "margin_mm=v.quantize(a - b, '0.01')|Batting glove padding against impact requirement.",
    "hockey-glove-padding|glove_padding_mm required_mm|"
    "a:positive:glove_padding_mm,b:positive:required_mm|-|padding_held padding_thin a>=b|"
    "margin_mm=v.quantize(a - b, '0.01')|"
    "Hockey glove padding against stick impact requirement.",
    "hockey-mouthguard|mouthguard_thickness_mm required_mm|"
    "a:positive:mouthguard_thickness_mm,b:positive:required_mm|-|"
    "mouthguard_held mouthguard_thin a>=b|margin_mm=v.quantize(a - b, '0.01')|"
    "Hockey mouthguard thickness against requirement.",
    "boxing-robe-length|robe_length_cm torso_cm|"
    "a:positive:robe_length_cm,b:positive:torso_cm|-|robe_long robe_short a>=b*1.5|"
    "robe_share_pct=pct(a, b)|Ring robe length share of torso.",
    "cricket-pad-length|pad_length_cm shin_cm|a:positive:pad_length_cm,b:positive:shin_cm|-|"
    "shin_covered shin_exposed a>=b*1|coverage_pct=pct(a, b)|"
    "Batting pad length coverage of the shin.",
    "hockey-shin-guard|shin_guard_length_cm shin_cm|"
    "a:positive:shin_guard_length_cm,b:positive:shin_cm|-|shin_covered shin_exposed a>=b*1|"
    "coverage_pct=pct(a, b)|Shin guard length coverage of the shin.",
    "hockey-skirt-length|skirt_length_cm thigh_cm|"
    "a:positive:skirt_length_cm,b:positive:thigh_cm|-|skirt_classic skirt_short a>=b*0.8|"
    "skirt_share_pct=pct(a, b)|Hockey skirt length proportion of thigh.",
    "hockey-sock-height|sock_height_cm shin_cm|a:positive:sock_height_cm,b:positive:shin_cm|"
    "-|shin_covered shin_exposed a>=b*1|coverage_pct=pct(a, b)|"
    "Hockey sock height coverage of the shin.",
    "cricket-sweater-weight|sweater_weight_g body_weight_kg|"
    "a:positive:sweater_weight_g,b:positive:body_weight_kg|-|"
    "sweater_light sweater_heavy a<=b*9|g_per_kg=v.quantize(a / b, '0.01')|"
    "Cricket sweater weight in grams per kilogram of body weight.",
    "hockey-kit-weight|kit_weight_g body_weight_kg|"
    "a:positive:kit_weight_g,b:positive:body_weight_kg|-|kit_light kit_heavy a<=b*12|"
    "g_per_kg=v.quantize(a / b, '0.01')|"
    "Hockey kit weight in grams per kilogram of body weight.",
    "hunting-camo-scale|camo_pattern_scale_cm distance_m|"
    "a:positive:camo_pattern_scale_cm,b:positive:distance_m|-|camo_macro camo_micro a>=10|"
    "scale_per_metre=v.quantize(a / b, '0.001')|"
    "Camouflage pattern scale against engagement distance.",
    "boxing-shorts-length|shorts_length_cm thigh_cm|"
    "a:positive:shorts_length_cm,b:positive:thigh_cm|-|shorts_classic shorts_short a>=b|"
    "shorts_share_pct=pct(a, b)|Boxing shorts length proportion of thigh.",
    "boxing-boot-height|boot_height_cm ankle_cm|"
    "a:positive:boot_height_cm,b:positive:ankle_cm|-|ankle_supported ankle_exposed a>b|"
    "margin_cm=v.quantize(a - b, '0.1')|Boxing boot height above the ankle.",
    "cricket-helmet-grille|helmet_grille_gap_mm ball_diameter_mm|"
    "a:positive:helmet_grille_gap_mm,b:positive:ball_diameter_mm|-|"
    "ball_excluded ball_enters a<b|gap_share_pct=pct(a, b)|"
    "Helmet grille gap against ball diameter exclusion.",
    "cricket-trouser-length|trouser_length_cm leg_cm|"
    "a:positive:trouser_length_cm,b:positive:leg_cm|-|trouser_full trouser_short a>=b|"
    "coverage_pct=pct(a, b)|Cricket trouser length coverage of the leg.",
    "hockey-face-mask|face_mask_gap_mm ball_diameter_mm|"
    "a:positive:face_mask_gap_mm,b:positive:ball_diameter_mm|-|ball_excluded ball_enters a<b|"
    "gap_share_pct=pct(a, b)|Face mask gap against ball diameter exclusion.",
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
