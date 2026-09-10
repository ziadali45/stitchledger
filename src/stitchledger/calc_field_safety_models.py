"""Field and ring safety arithmetic split from safety models."""

from __future__ import annotations

from stitchledger.engine import Comparison, comparison_rows, model_rows

FIELD_SAFETY_CALCS = comparison_rows("quality",
    Comparison(name="hunting-blaze-orange", params="blaze_orange_bp:bp required_bp:bp",
        held="visible_held", low="visible_low", test="a>=b", field="margin_bp=a - b",
        summary="Blaze orange coverage share against visibility requirement."),
    Comparison(name="hunting-scent-control", params="scent_control_bp:bp required_bp:bp",
        held="scent_held", low="scent_detectable", test="a>=b",
        field="margin_bp=a - b", summary="Scent control treatment share against requirement."),
    Comparison(name="boxing-headguard", params="headguard_coverage_bp:bp required_bp:bp",
        held="headguard_held", low="headguard_gap", test="a>=b", field="margin_bp=a - b",
        summary="Headguard coverage share against sparring requirement."),
    Comparison(name="boxing-groin-guard", params="groin_guard_coverage_bp:bp required_bp:bp",
        held="guard_held", low="guard_gap", test="a>=b", field="margin_bp=a - b",
        summary="Groin guard coverage share against requirement."),
    Comparison(name="cricket-abdominal-guard",
        params="box_coverage_bp:bp required_bp:bp", held="guard_held", low="guard_gap", test="a>=b",
        field="margin_bp=a - b", summary="Abdominal guard coverage share against requirement."),
    Comparison(name="cricket-thigh-pad", params="thigh_pad_coverage_bp:bp required_bp:bp",
        held="thigh_covered", low="thigh_exposed", test="a>=b",
        field="margin_bp=a - b", summary="Thigh pad coverage share against requirement."),
    Comparison(name="boxing-glove-weight",
        params="glove_weight_oz required_oz", held="glove_class_held",
        low="glove_light", test="a>=b", field="margin_oz=v.quantize(a - b, '0.1')",
        summary="Boxing glove weight against the bout requirement."),
    Comparison(name="boxing-mouthguard",
        params="mouthguard_thickness_mm required_mm", held="mouthguard_held",
        low="mouthguard_thin", test="a>=b", field="margin_mm=v.quantize(a - b, '0.01')",
        summary="Mouthguard thickness against impact requirement."),
    Comparison(name="cricket-glove-padding",
        params="glove_padding_mm required_mm", held="padding_held",
        low="padding_thin", test="a>=b", field="margin_mm=v.quantize(a - b, '0.01')",
        summary="Batting glove padding against impact requirement."),
    Comparison(name="hockey-glove-padding",
        params="glove_padding_mm required_mm", held="padding_held", low="padding_thin", test="a>=b",
        field="margin_mm=v.quantize(a - b, '0.01')",
        summary="Hockey glove padding against stick impact requirement."),
    Comparison(name="hockey-mouthguard",
        params="mouthguard_thickness_mm required_mm", held="mouthguard_held", low="mouthguard_thin",
        test="a>=b", field="margin_mm=v.quantize(a - b, '0.01')",
        summary="Hockey mouthguard thickness against requirement."),
    Comparison(name="boxing-robe-length",
        params="robe_length_cm torso_cm", held="robe_long", low="robe_short", test="a>=b*1.5",
        field="robe_share_pct=pct(a, b)", summary="Ring robe length share of torso."),
    Comparison(name="cricket-pad-length",
        params="pad_length_cm shin_cm", held="shin_covered", low="shin_exposed", test="a>=b*1",
        field="coverage_pct=pct(a, b)", summary="Batting pad length coverage of the shin."),
    Comparison(name="hockey-shin-guard", params="shin_guard_length_cm shin_cm",
        held="shin_covered", low="shin_exposed", test="a>=b*1", field="coverage_pct=pct(a, b)",
        summary="Shin guard length coverage of the shin."),
    Comparison(name="hockey-skirt-length", params="skirt_length_cm thigh_cm",
        held="skirt_classic", low="skirt_short", test="a>=b*0.8",
        field="skirt_share_pct=pct(a, b)", summary="Hockey skirt length proportion of thigh."),
    Comparison(name="hockey-sock-height", params="sock_height_cm shin_cm", held="shin_covered",
        low="shin_exposed", test="a>=b*1",
        field="coverage_pct=pct(a, b)", summary="Hockey sock height coverage of the shin."),
    Comparison(name="cricket-sweater-weight",
        params="sweater_weight_g body_weight_kg", held="sweater_light", low="sweater_heavy",
        test="a<=b*9", field="g_per_kg=v.quantize(a / b, '0.01')",
        summary="Cricket sweater weight in grams per kilogram of body weight."),
    Comparison(name="hockey-kit-weight", params="kit_weight_g body_weight_kg", held="kit_light",
        low="kit_heavy", test="a<=b*12", field="g_per_kg=v.quantize(a / b, '0.01')",
        summary="Hockey kit weight in grams per kilogram of body weight."),
    Comparison(name="hunting-camo-scale",
        params="camo_pattern_scale_cm distance_m", held="camo_macro",
        low="camo_micro", test="a>=10", field="scale_per_metre=v.quantize(a / b, '0.001')",
        summary="Camouflage pattern scale against engagement distance."),
    Comparison(name="boxing-shorts-length",
        params="shorts_length_cm thigh_cm", held="shorts_classic", low="shorts_short", test="a>=b",
        field="shorts_share_pct=pct(a, b)", summary="Boxing shorts length proportion of thigh."),
    Comparison(name="boxing-boot-height",
        params="boot_height_cm ankle_cm", held="ankle_supported", low="ankle_exposed", test="a>b",
        field="margin_cm=v.quantize(a - b, '0.1')", summary="Boxing boot height above the ankle."),
    Comparison(name="cricket-helmet-grille", params="helmet_grille_gap_mm ball_diameter_mm",
        held="ball_excluded", low="ball_enters", test="a<b", field="gap_share_pct=pct(a, b)",
        summary="Helmet grille gap against ball diameter exclusion."),
    Comparison(name="cricket-trouser-length",
        params="trouser_length_cm leg_cm", held="trouser_full", low="trouser_short", test="a>=b",
        field="coverage_pct=pct(a, b)", summary="Cricket trouser length coverage of the leg."),
    Comparison(name="hockey-face-mask", params="face_mask_gap_mm ball_diameter_mm",
        held="ball_excluded", low="ball_enters", test="a<b",
        field="gap_share_pct=pct(a, b)", summary="Face mask gap against ball diameter exclusion."),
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

FIRE_SAFETY_MODEL_CALCS = model_rows("quality",
    "sprinkler-density|area_m2 density_l_min_m2 heads:i|area_m2:positive:area_m2,"
    "density:positive:density_l_min_m2,head_count:positive_int:heads|demand=area_m2 * density|"
    "demand_high demand_standard demand > 2000|demand_l_min=v.quantize(demand);"
    "flow_per_head_l_min=v.quantize(demand / head_count);area_per_head_m2=v.quantize(area_m2 / "
    "head_count)|Sprinkler flow demand and flow per head at a design density.~Design density "
    "times protected area is the water demand the pump and tank must meet, flow per head "
    "checks the selected sprinkler against its listing at that demand.",
    "extinguisher-coverage|area_m2 coverage_per_unit_m2 units:i|area_m2:positive:area_m2,"
    "coverage_each:positive:coverage_per_unit_m2,provided:positive_int:units|"
    "required=ceil(area_m2 / coverage_each)|extinguishers_short extinguishers_covered provided "
    "< required|required_units=required;provided_units=provided;shortfall_units=max(required - "
    "provided, 0)|Extinguishers required for an area against units provided.~Travel-distance "
    "rules cap the area one extinguisher covers, required units against provided states the "
    "shortfall an audit would raise before it is raised.",
    "evacuation-flow-time|occupants:i exit_width_m flow_per_m_min|"
    "occupant_count:positive_int:occupants,exit_width:positive:exit_width_m,"
    "specific_flow:positive:flow_per_m_min|flow_minutes=Decimal(occupant_count) / (exit_width "
    "* specific_flow)|evacuation_slow evacuation_clear flow_minutes > 2|"
    "flow_minutes=v.quantize(flow_minutes);"
    "occupants_per_metre=v.quantize(Decimal(occupant_count) / exit_width);"
    "required_width_m=v.quantize(Decimal(occupant_count) / (specific_flow * 2))|Evacuation "
    "flow time through the available exit width.~Occupants divided by exit width times "
    "specific flow is the queueing time at the doors, against a two-minute target it states "
    "whether width or headcount is the binding constraint.",
    "smoke-vent-area|floor_area_m2 vent_ratio_bp:bp vents:i|floor_area:positive:floor_area_m2,"
    "vent_share:bp_frac:vent_ratio_bp,vent_count:positive_int:vents|vent_area=floor_area * "
    "vent_share|venting_large venting_standard vent_share > Decimal('0.05')|"
    "vent_area_m2=v.quantize(vent_area);area_per_vent_m2=v.quantize(vent_area / vent_count);"
    "vent_ratio_pct=v.quantize(vent_share * 100)|Smoke vent area required as a share of floor "
    "area, per vent.~Natural smoke venting is sized as a percentage of floor area, total vent "
    "area and area per vent check the roof provision against the stated ratio.",
    "fire-load-density|combustible_kg calorific_mj_kg area_m2|"
    "combustible_kg:positive:combustible_kg,calorific:positive:calorific_mj_kg,"
    "area_m2:positive:area_m2|density=combustible_kg * calorific / area_m2|fire_load_high "
    "fire_load_moderate density > 1000|fire_load_mj=v.quantize(combustible_kg * calorific);"
    "density_mj_m2=v.quantize(density);kg_per_m2=v.quantize(combustible_kg / area_m2)|Fire "
    "load density of stored combustibles per square metre.~Mass times calorific value over "
    "floor area is the energy a compartment fire must dissipate, density bands drive the "
    "sprinkler and separation requirements that follow.",
    "emergency-light-duration|battery_ah load_w voltage|battery_ah:positive:battery_ah,"
    "load_w:positive:load_w,voltage:positive:voltage|duration_hours=battery_ah * voltage / "
    "load_w|duration_short duration_held duration_hours < 3|stored_wh=v.quantize(battery_ah * "
    "voltage);duration_hours=v.quantize(duration_hours);margin_hours=v.quantize(duration_hours "
    "- 3)|Emergency lighting duration from battery capacity and load.~Battery amp-hours times "
    "voltage is stored energy, divided by the lighting load it states the duration against the "
    "three hours escape lighting is normally required to hold.",
    "evacuation-travel-time|distance_m speed_m_min doors:i|distance_m:positive:distance_m,"
    "speed:positive:speed_m_min,door_count:positive_int:doors|travel_minutes=distance_m / "
    "speed|travel_long travel_within_limit distance_m > 45|"
    "travel_minutes=v.quantize(travel_minutes);travel_seconds=v.quantize(travel_minutes * 60);"
    "metres_per_door=v.quantize(distance_m / door_count)|Travel time to the nearest exit at "
    "walking speed, per door load.~Flow time queues at doors, travel time walks to them. The "
    "sum is the evacuation estimate, and distance against a 45-metre travel limit is the "
    "layout check behind it.",
    "sprinkler-tank-duration|tank_litres demand_l_min reserve_minutes:i|"
    "tank_litres:positive:tank_litres,demand:positive:demand_l_min,"
    "reserve_minutes:positive_int:reserve_minutes|duration=tank_litres / demand|tank_short "
    "tank_held duration < reserve_minutes|duration_minutes=v.quantize(duration);"
    "required_litres=v.quantize(demand * reserve_minutes);margin_litres=v.quantize(tank_litres "
    "- demand * reserve_minutes)|Sprinkler tank duration at design demand against reserve "
    "time.~Tank volume divided by demand is how long sprinklers run before the tank empties, "
    "against the required reserve it states whether storage or demand is the shortfall.",
    "fabric-ignition-margin|fabric_kg ignition_temp_c ambient_c|fabric_kg:positive:fabric_kg,"
    "ignition_temp:positive:ignition_temp_c,ambient_temp:positive:ambient_c|"
    "margin=ignition_temp - ambient_temp|ignition_close ignition_distant margin < 100|"
    "margin_c=v.quantize(margin);fabric_kg=v.quantize(fabric_kg);"
    "margin_pct_of_ignition=v.quantize(margin * 100 / ignition_temp)|Ignition temperature "
    "margin over the hottest ambient exposure.~Stored fabric near heat sources lives on the "
    "gap between ambient peak and ignition, the margin in degrees, with the mass at risk, "
    "ranks which store needs separation first.",
    "hose-reel-reach|hose_length_m pressure_bar nozzle_mm|hose_length:positive:hose_length_m,"
    "pressure:positive:pressure_bar,nozzle_mm:positive:nozzle_mm|jet_reach=pressure * "
    "nozzle_mm / 10|reach_short reach_held jet_reach < 10|jet_reach_m=v.quantize(jet_reach);"
    "protected_radius_m=v.quantize(hose_length + jet_reach);"
    "hose_length_m=v.quantize(hose_length)|Hose-reel jet reach estimate from pressure and "
    "nozzle size.~Jet range grows with pressure and nozzle diameter, reach against hose length "
    "states the radius one reel actually protects before a second reel is the answer.",
    "smoke-detector-density|detectors:i area_m2 spacing_m|"
    "detector_count:positive_int:detectors,area_m2:positive:area_m2,"
    "spacing_m:positive:spacing_m|area_each=area_m2 / detector_count;spacing_area=spacing_m * "
    "spacing_m|detection_sparse detection_dense area_each > spacing_area|"
    "area_per_detector_m2=v.quantize(area_each);spacing_area_m2=v.quantize(spacing_area);"
    "required_detectors=ceil(area_m2 / spacing_area)|Smoke detector coverage area each against "
    "spacing provision.~Area per detector against the spacing square states whether detection "
    "coverage is dense enough to catch a smouldering bale before it is a compartment fire.",
    "fire-drill-coverage|workers:i trained:i drills_per_year:i|"
    "worker_count:positive_int:workers,trained_count:positive_int:trained,"
    "drill_count:positive_int:drills_per_year|!2:out_of_range:trained cannot exceed "
    "workers:trained:trained_count > worker_count;trained_share=Decimal(trained_count) / "
    "worker_count|coverage_thin coverage_held trained_share < Decimal('0.1')|"
    "trained_pct=v.quantize(trained_share * 100);"
    "workers_per_trained=v.quantize(Decimal(worker_count) / trained_count);"
    "drills_per_year=drill_count|Trained-worker share and drill frequency against the "
    "roster.~Evacuation plans assume trained marshals on every shift, trained share at the "
    "stated drill frequency states whether coverage is a roster fact or a certificate on the "
    "wall."
)
