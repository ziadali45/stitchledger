"""Field and ring safety arithmetic split from safety models."""

from __future__ import annotations

from stitchledger.engine import Comparison, comparison_rows, model_rows

FIELD_SAFETY_CALCS = comparison_rows(
    "quality",
    Comparison(
        name="hunting-blaze-orange",
        params="blaze_orange_bp:bp required_bp:bp",
        held="visible_held",
        low="visible_low",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Blaze orange coverage share against visibility requirement.",
    ),
    Comparison(
        name="hunting-scent-control",
        params="scent_control_bp:bp required_bp:bp",
        held="scent_held",
        low="scent_detectable",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Scent control treatment share against requirement.",
    ),
    Comparison(
        name="boxing-headguard",
        params="headguard_coverage_bp:bp required_bp:bp",
        held="headguard_held",
        low="headguard_gap",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Headguard coverage share against sparring requirement.",
    ),
    Comparison(
        name="boxing-groin-guard",
        params="groin_guard_coverage_bp:bp required_bp:bp",
        held="guard_held",
        low="guard_gap",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Groin guard coverage share against requirement.",
    ),
    Comparison(
        name="cricket-abdominal-guard",
        params="box_coverage_bp:bp required_bp:bp",
        held="guard_held",
        low="guard_gap",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Abdominal guard coverage share against requirement.",
    ),
    Comparison(
        name="cricket-thigh-pad",
        params="thigh_pad_coverage_bp:bp required_bp:bp",
        held="thigh_covered",
        low="thigh_exposed",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Thigh pad coverage share against requirement.",
    ),
    Comparison(
        name="boxing-glove-weight",
        params="glove_weight_oz required_oz",
        held="glove_class_held",
        low="glove_light",
        test="a>=b",
        field="margin_oz~0.1=a - b",
        summary="Boxing glove weight against the bout requirement.",
    ),
    Comparison(
        name="boxing-mouthguard",
        params="mouthguard_thickness_mm required_mm",
        held="mouthguard_held",
        low="mouthguard_thin",
        test="a>=b",
        field="margin_mm~0.01=a - b",
        summary="Mouthguard thickness against impact requirement.",
    ),
    Comparison(
        name="cricket-glove-padding",
        params="glove_padding_mm required_mm",
        held="padding_held",
        low="padding_thin",
        test="a>=b",
        field="margin_mm~0.01=a - b",
        summary="Batting glove padding against impact requirement.",
    ),
    Comparison(
        name="hockey-glove-padding",
        params="glove_padding_mm required_mm",
        held="padding_held",
        low="padding_thin",
        test="a>=b",
        field="margin_mm~0.01=a - b",
        summary="Hockey glove padding against stick impact requirement.",
    ),
    Comparison(
        name="hockey-mouthguard",
        params="mouthguard_thickness_mm required_mm",
        held="mouthguard_held",
        low="mouthguard_thin",
        test="a>=b",
        field="margin_mm~0.01=a - b",
        summary="Hockey mouthguard thickness against requirement.",
    ),
    Comparison(
        name="boxing-robe-length",
        params="robe_length_cm torso_cm",
        held="robe_long",
        low="robe_short",
        test="a>=b*1.5",
        field="robe_share_pct=pct(a, b)",
        summary="Ring robe length share of torso.",
    ),
    Comparison(
        name="cricket-pad-length",
        params="pad_length_cm shin_cm",
        held="shin_covered",
        low="shin_exposed",
        test="a>=b*1",
        field="coverage_pct=pct(a, b)",
        summary="Batting pad length coverage of the shin.",
    ),
    Comparison(
        name="hockey-shin-guard",
        params="shin_guard_length_cm shin_cm",
        held="shin_covered",
        low="shin_exposed",
        test="a>=b*1",
        field="coverage_pct=pct(a, b)",
        summary="Shin guard length coverage of the shin.",
    ),
    Comparison(
        name="hockey-skirt-length",
        params="skirt_length_cm thigh_cm",
        held="skirt_classic",
        low="skirt_short",
        test="a>=b*0.8",
        field="skirt_share_pct=pct(a, b)",
        summary="Hockey skirt length proportion of thigh.",
    ),
    Comparison(
        name="hockey-sock-height",
        params="sock_height_cm shin_cm",
        held="shin_covered",
        low="shin_exposed",
        test="a>=b*1",
        field="coverage_pct=pct(a, b)",
        summary="Hockey sock height coverage of the shin.",
    ),
    Comparison(
        name="cricket-sweater-weight",
        params="sweater_weight_g body_weight_kg",
        held="sweater_light",
        low="sweater_heavy",
        test="a<=b*9",
        field="g_per_kg~0.01=a / b",
        summary="Cricket sweater weight in grams per kilogram of body weight.",
    ),
    Comparison(
        name="hockey-kit-weight",
        params="kit_weight_g body_weight_kg",
        held="kit_light",
        low="kit_heavy",
        test="a<=b*12",
        field="g_per_kg~0.01=a / b",
        summary="Hockey kit weight in grams per kilogram of body weight.",
    ),
    Comparison(
        name="hunting-camo-scale",
        params="camo_pattern_scale_cm distance_m",
        held="camo_macro",
        low="camo_micro",
        test="a>=10",
        field="scale_per_metre~0.001=a / b",
        summary="Camouflage pattern scale against engagement distance.",
    ),
    Comparison(
        name="boxing-shorts-length",
        params="shorts_length_cm thigh_cm",
        held="shorts_classic",
        low="shorts_short",
        test="a>=b",
        field="shorts_share_pct=pct(a, b)",
        summary="Boxing shorts length proportion of thigh.",
    ),
    Comparison(
        name="boxing-boot-height",
        params="boot_height_cm ankle_cm",
        held="ankle_supported",
        low="ankle_exposed",
        test="a>b",
        field="margin_cm~0.1=a - b",
        summary="Boxing boot height above the ankle.",
    ),
    Comparison(
        name="cricket-helmet-grille",
        params="helmet_grille_gap_mm ball_diameter_mm",
        held="ball_excluded",
        low="ball_enters",
        test="a<b",
        field="gap_share_pct=pct(a, b)",
        summary="Helmet grille gap against ball diameter exclusion.",
    ),
    Comparison(
        name="cricket-trouser-length",
        params="trouser_length_cm leg_cm",
        held="trouser_full",
        low="trouser_short",
        test="a>=b",
        field="coverage_pct=pct(a, b)",
        summary="Cricket trouser length coverage of the leg.",
    ),
    Comparison(
        name="hockey-face-mask",
        params="face_mask_gap_mm ball_diameter_mm",
        held="ball_excluded",
        low="ball_enters",
        test="a<b",
        field="gap_share_pct=pct(a, b)",
        summary="Face mask gap against ball diameter exclusion.",
    ),
    "hunting-boot-insulation|boot_insulation_gsm:i temperature_c:s|gsm:positive_int,"
    "temp:decimal|-|boots_warm boots_cold gsm >= 400 or temp >= 0|gsm=gsm|Hunting boot "
    "insulation against temperature class..",
    "hunting-shell-pockets|jacket_pocket_count:i shells:i|pockets:positive_int,"
    "shells:positive_int|-|shells_carried shells_short pockets * 10 >= shells|"
    "shells_per_pocket~0.01=Decimal(shells) / pockets|Shell pocket provision against "
    "shells carried..",
    "hunting-trigger-glove|glove_trigger_finger_mm required_mm|thickness:positive,"
    "required:positive|-|trigger_feel_held trigger_numb thickness <= required|"
    "margin_mm~0.01=required - thickness|Trigger finger glove thickness against feel "
    "requirement..",
    "hunting-pack-load|pack_volume_litres load_kg|volume:positive,load:positive|-|"
    "pack_heavy pack_standard load > 15|kg_per_litre~0.001=load / volume|Hunting pack "
    "load density against carry comfort..",
    "hunting-quiet-fabric|quiet_fabric_db limit_db|noise:decimal,limit:positive|-|"
    "fabric_quiet fabric_noisy noise <= limit|margin_db~0.1=limit - noise|Fabric noise "
    "level against quiet requirement..",
    "boxing-hand-wrap|hand_wrap_length_m hand_circumference_cm|wrap:positive,"
    "hand:positive|wraps=wrap * 100 / hand|wrap_ample wrap_short wraps >= 20|wraps~0.1|"
    "Hand wrap length in wraps around the hand..",
    "cricket-spike-density|spike_count:i sole_area_cm2|spikes:positive_int,"
    "sole:positive|density=spikes * 100 / sole|traction_held traction_sparse density "
    ">= 6|spikes_per_100cm2~0.01=density|Cricket shoe spike density over the sole..",
    "hockey-stud-density|shoe_stud_count:i sole_area_cm2|studs:positive_int,"
    "sole:positive|density=studs * 100 / sole|traction_held traction_sparse density >= "
    "8|studs_per_100cm2~0.01=density|Hockey shoe stud density over the sole..",
)

FIRE_SAFETY_MODEL_CALCS = model_rows(
    "quality",
    "sprinkler-density|area_m2 density_l_min_m2 heads:i|area_m2:positive,"
    "density:positive,head_count:positive_int|demand=area_m2 * density|demand_high "
    "demand_standard demand > 2000|demand_l_min~=demand;flow_per_head_l_min~=demand / "
    "head_count;area_per_head_m2~=area_m2 / head_count|Sprinkler flow demand and flow "
    "per head at a design density.~Design density times protected area is the water "
    "demand the pump and tank must meet, flow per head checks the selected sprinkler "
    "against its listing at that demand.",
    "extinguisher-coverage|area_m2 coverage_per_unit_m2 units:i|area_m2:positive,"
    "coverage_each:positive,provided:positive_int|required=ceil(area_m2 / "
    "coverage_each)|extinguishers_short extinguishers_covered provided < required|"
    "required_units=required;provided_units=provided;shortfall_units=max(required - "
    "provided, 0)|Extinguishers required for an area against units "
    "provided.~Travel-distance rules cap the area one extinguisher covers, required "
    "units against provided states the shortfall an audit would raise before it is "
    "raised.",
    "evacuation-flow-time|occupants:i exit_width_m flow_per_m_min|"
    "occupant_count:positive_int,exit_width:positive,specific_flow:positive|"
    "flow_minutes=Decimal(occupant_count) / (exit_width * specific_flow)|"
    "evacuation_slow evacuation_clear flow_minutes > 2|flow_minutes~;"
    "occupants_per_metre~=Decimal(occupant_count) / exit_width;"
    "required_width_m~=Decimal(occupant_count) / (specific_flow * 2)|Evacuation flow "
    "time through the available exit width.~Occupants divided by exit width times "
    "specific flow is the queueing time at the doors, against a two-minute target it "
    "states whether width or headcount is the binding constraint.",
    "smoke-vent-area|floor_area_m2 vent_ratio_bp:bp vents:i|floor_area:positive,"
    "vent_share:bp_frac,vent_count:positive_int|vent_area=floor_area * vent_share|"
    "venting_large venting_standard vent_share > Decimal('0.05')|"
    "vent_area_m2~=vent_area;area_per_vent_m2~=vent_area / vent_count;"
    "vent_ratio_pct~=vent_share * 100|Smoke vent area required as a share of floor "
    "area, per vent.~Natural smoke venting is sized as a percentage of floor area, "
    "total vent area and area per vent check the roof provision against the stated "
    "ratio.",
    "fire-load-density|combustible_kg calorific_mj_kg area_m2|combustible_kg:positive,"
    "calorific:positive,area_m2:positive|density=combustible_kg * calorific / area_m2|"
    "fire_load_high fire_load_moderate density > 1000|fire_load_mj~=combustible_kg * "
    "calorific;density_mj_m2~=density;kg_per_m2~=combustible_kg / area_m2|Fire load "
    "density of stored combustibles per square metre.~Mass times calorific value over "
    "floor area is the energy a compartment fire must dissipate, density bands drive "
    "the sprinkler and separation requirements that follow.",
    "emergency-light-duration|battery_ah load_w voltage|battery_ah:positive,"
    "load_w:positive,voltage:positive|duration_hours=battery_ah * voltage / load_w|"
    "duration_short duration_held duration_hours < 3|stored_wh~=battery_ah * voltage;"
    "duration_hours~;margin_hours~=duration_hours - 3|Emergency lighting duration from "
    "battery capacity and load.~Battery amp-hours times voltage is stored energy, "
    "divided by the lighting load it states the duration against the three hours "
    "escape lighting is normally required to hold.",
    "evacuation-travel-time|distance_m speed_m_min doors:i|distance_m:positive,"
    "speed:positive,door_count:positive_int|travel_minutes=distance_m / speed|"
    "travel_long travel_within_limit distance_m > 45|travel_minutes~;"
    "travel_seconds~=travel_minutes * 60;metres_per_door~=distance_m / door_count|"
    "Travel time to the nearest exit at walking speed, per door load.~Flow time queues "
    "at doors, travel time walks to them. The sum is the evacuation estimate, and "
    "distance against a 45-metre travel limit is the layout check behind it.",
    "sprinkler-tank-duration|tank_litres demand_l_min reserve_minutes:i|"
    "tank_litres:positive,demand:positive,reserve_minutes:positive_int|"
    "duration=tank_litres / demand|tank_short tank_held duration < reserve_minutes|"
    "duration_minutes~=duration;required_litres~=demand * reserve_minutes;"
    "margin_litres~=tank_litres - demand * reserve_minutes|Sprinkler tank duration at "
    "design demand against reserve time.~Tank volume divided by demand is how long "
    "sprinklers run before the tank empties, against the required reserve it states "
    "whether storage or demand is the shortfall.",
    "fabric-ignition-margin|fabric_kg ignition_temp_c ambient_c|fabric_kg:positive,"
    "ignition_temp:positive,ambient_temp:positive|margin=ignition_temp - ambient_temp|"
    "ignition_close ignition_distant margin < 100|margin_c~=margin;fabric_kg~;"
    "margin_pct_of_ignition~=margin * 100 / ignition_temp|Ignition temperature margin "
    "over the hottest ambient exposure.~Stored fabric near heat sources lives on the "
    "gap between ambient peak and ignition, the margin in degrees, with the mass at "
    "risk, ranks which store needs separation first.",
    "hose-reel-reach|hose_length_m pressure_bar nozzle_mm|hose_length:positive,"
    "pressure:positive,nozzle_mm:positive|jet_reach=pressure * nozzle_mm / 10|"
    "reach_short reach_held jet_reach < 10|jet_reach_m~=jet_reach;"
    "protected_radius_m~=hose_length + jet_reach;hose_length_m~=hose_length|Hose-reel "
    "jet reach estimate from pressure and nozzle size.~Jet range grows with pressure "
    "and nozzle diameter, reach against hose length states the radius one reel "
    "actually protects before a second reel is the answer.",
    "smoke-detector-density|detectors:i area_m2 spacing_m|detector_count:positive_int,"
    "area_m2:positive,spacing_m:positive|area_each=area_m2 / detector_count;"
    "spacing_area=spacing_m * spacing_m|detection_sparse detection_dense area_each > "
    "spacing_area|area_per_detector_m2~=area_each;spacing_area_m2~=spacing_area;"
    "required_detectors=ceil(area_m2 / spacing_area)|Smoke detector coverage area each "
    "against spacing provision.~Area per detector against the spacing square states "
    "whether detection coverage is dense enough to catch a smouldering bale before it "
    "is a compartment fire.",
    "fire-drill-coverage|workers:i trained:i drills_per_year:i|"
    "worker_count:positive_int,trained_count:positive_int,drill_count:positive_int|"
    "!2:out_of_range:trained cannot exceed workers:trained:trained_count > "
    "worker_count;trained_share=Decimal(trained_count) / worker_count|coverage_thin "
    "coverage_held trained_share < Decimal('0.1')|trained_pct~=trained_share * 100;"
    "workers_per_trained~=Decimal(worker_count) / trained_count;"
    "drills_per_year=drill_count|Trained-worker share and drill frequency against the "
    "roster.~Evacuation plans assume trained marshals on every shift, trained share at "
    "the stated drill frequency states whether coverage is a roster fact or a "
    "certificate on the wall.",
)
