"""Cycling and court ergonomics arithmetic split from ergonomics models."""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("quality")


C.models(
    "cycling-leg-gripper|leg_gripper_cn required_cn|"
    "a:positive:leg_gripper_cn,b:positive:required_cn|-|gripper_holds gripper_slips a>=b|"
    "margin_cn=v.quantize(a - b, '0.1')|Leg gripper force against ride-up resistance.",
    "yoga-strap-reach|strap_length_cm reach_cm|"
    "a:positive:strap_length_cm,b:positive:reach_cm|-|strap_reaches strap_short a>=b|"
    "margin_cm=v.quantize(a - b, '0.1')|Yoga strap length against reach extension need.",
    "yoga-bolster-support|bolster_length_cm spine_cm|"
    "a:positive:bolster_length_cm,b:positive:spine_cm|-|bolster_supports bolster_short a>=b|"
    "margin_cm=v.quantize(a - b, '0.1')|Bolster length against spine support length.",
    "rowing-oar-grip|glove_grip_cn oar_tension_cn|"
    "a:positive:glove_grip_cn,b:positive:oar_tension_cn|-|oar_held oar_slips a>=b|"
    "margin_cn=v.quantize(a - b, '0.1')|Glove grip against oar handle tension.",
    "triathlon-race-belt|race_belt_length_cm waist_cm|"
    "a:positive:race_belt_length_cm,b:positive:waist_cm|-|belt_fits belt_tight a>=b|"
    "ease_cm=v.quantize(a - b, '0.1')|Race belt length ease over waist.",
    "badminton-wristband|wristband_absorbency_ml sweat_ml|"
    "a:positive:wristband_absorbency_ml,b:positive:sweat_ml|-|"
    "wristband_holds wristband_saturated a>=b|margin_ml=v.quantize(a - b, '0.1')|"
    "Wristband absorbency against match sweat volume.",
    "badminton-headband|headband_absorbency_ml sweat_ml|"
    "a:positive:headband_absorbency_ml,b:positive:sweat_ml|-|"
    "headband_holds headband_saturated a>=b|margin_ml=v.quantize(a - b, '0.1')|"
    "Headband absorbency against match sweat volume.",
    "cycling-sleeve-length|sleeve_length_cm arm_length_cm|"
    "a:positive:sleeve_length_cm,b:positive:arm_length_cm|-|"
    "sleeve_aero sleeve_short a>=b*0.8|sleeve_share_pct=pct(a, b)|"
    "Aero sleeve length against arm length.",
    "cycling-jersey-zip|zip_length_cm torso_cm|a:positive:zip_length_cm,b:positive:torso_cm|"
    "-|zip_full zip_partial a>=b*0.9|zip_share_pct=pct(a, b)|"
    "Full-length zip share of torso for ventilation.",
    "cycling-shorts-inseam|shorts_inseam_cm thigh_cm|"
    "a:positive:shorts_inseam_cm,b:positive:thigh_cm|-|inseam_long inseam_short a>=b*0.7|"
    "inseam_share_pct=pct(a, b)|Shorts inseam proportion of thigh length.",
    "rowing-shorts-inseam|shorts_inseam_cm thigh_cm|"
    "a:positive:shorts_inseam_cm,b:positive:thigh_cm|-|inseam_long inseam_short a>=b*0.7|"
    "inseam_share_pct=pct(a, b)|Rowing shorts inseam proportion of thigh.",
    "badminton-shorts-length|shorts_length_cm thigh_cm|"
    "a:positive:shorts_length_cm,b:positive:thigh_cm|-|shorts_classic shorts_short a>=b*0.8|"
    "shorts_share_pct=pct(a, b)|Badminton shorts length proportion of thigh.",
    "badminton-skirt-length|skirt_length_cm thigh_cm|"
    "a:positive:skirt_length_cm,b:positive:thigh_cm|-|skirt_classic skirt_short a>=b*0.8|"
    "skirt_share_pct=pct(a, b)|Badminton skirt length proportion of thigh.",
    "yoga-legging-stretch|legging_stretch_bp:bp required_bp:bp|"
    "a:integer+dec:legging_stretch_bp,b:integer+dec:required_bp|-|"
    "stretch_held stretch_restricts a>=b|margin_bp=a - b|"
    "Legging four-way stretch against pose requirement.",
    "yoga-top-stay|top_stay_bp:bp required_bp:bp|"
    "a:integer+dec:top_stay_bp,b:integer+dec:required_bp|-|top_stays top_slides a>=b|"
    "margin_bp=a - b|Top stay-put share in inversions against requirement.",
    "yoga-grip-socks|grip_socks_bp:bp required_bp:bp|"
    "a:integer+dec:grip_socks_bp,b:integer+dec:required_bp|-|grip_held grip_slips a>=b|"
    "margin_bp=a - b|Grip sock traction share against studio requirement.",
    "rowing-unisuit-stretch|unisuit_stretch_bp:bp required_bp:bp|"
    "a:integer+dec:unisuit_stretch_bp,b:integer+dec:required_bp|-|"
    "stroke_free stroke_restricted a>=b|margin_bp=a - b|"
    "Unisuit stretch against stroke movement requirement.",
    "running-arm-sleeve|arm_sleeve_compression_bp:bp required_bp:bp|"
    "a:integer+dec:arm_sleeve_compression_bp,b:integer+dec:required_bp|-|"
    "compression_held compression_light a>=b|margin_bp=a - b|"
    "Arm sleeve compression against requirement.",
    "badminton-shirt-weight|shirt_weight_g body_weight_kg|"
    "a:positive:shirt_weight_g,b:positive:body_weight_kg|-|shirt_light shirt_heavy a<=b*2|"
    "g_per_kg=v.quantize(a / b, '0.01')|"
    "Badminton shirt weight in grams per kilogram of body weight.",
    "badminton-kit-weight|kit_weight_g body_weight_kg|"
    "a:positive:kit_weight_g,b:positive:body_weight_kg|-|kit_light kit_heavy a<=b*6|"
    "g_per_kg=v.quantize(a / b, '0.01')|"
    "Badminton kit weight in grams per kilogram of body weight.",
    "cycling-bib-strap|bib_strap_width_cm torso_cm|"
    "a:positive:bib_strap_width_cm,b:positive:torso_cm|-|strap_wide strap_narrow a>=5|"
    "strap_share_pct=pct(a, b)|Bib strap width proportion for shoulder comfort.",
    "cycling-reflective-area|reflective_area_cm2 required_cm2|"
    "a:decimal:reflective_area_cm2,b:positive:required_cm2|-|visible_held visible_low a>=b|"
    "margin_cm2=v.quantize(a - b, '0.1')|Reflective area on the kit against night visibility.",
    "yoga-mat-cushioning|mat_thickness_mm joint_load_kg|"
    "a:positive:mat_thickness_mm,b:positive:joint_load_kg|-|mat_cushioned mat_thin a>=6|"
    "mm_per_kg=v.quantize(a / b, '0.001')|Mat thickness cushioning against joint load.",
    "rowing-splash-top|splash_top_head_mm:i required_mm:i|"
    "a:positive_int+dec:splash_top_head_mm,b:positive_int+dec:required_mm|-|"
    "splash_held splash_leaks a>=b|margin_mm=a - b|"
    "Splash top water resistance against requirement.",
    "rowing-visor-shade|visor_brim_cm face_width_cm|"
    "a:positive:visor_brim_cm,b:positive:face_width_cm|-|visor_shades visor_narrow a>=b/2|"
    "brim_ratio=v.quantize(a / b, '0.001')|Rowing visor brim shade proportion.",
    "triathlon-gel-pockets|trisuit_pocket_count:i gels:i|"
    "a:positive_int+dec:trisuit_pocket_count,b:positive_int+dec:gels|-|"
    "gels_carried gels_short a>=b|margin=a - b|"
    "Trisuit gel pocket provision against gels carried.",
    "triathlon-elastic-laces|shoe_elastic_laces:i transition_saving_seconds:i|"
    "a:nonnegative_int+dec:shoe_elastic_laces,b:nonnegative_int+dec:transition_saving_seconds|"
    "-|laces_fitted laces_standard a>=2|saving_seconds=b|"
    "Elastic lace provision and transition saving.",
    "triathlon-aero-helmet|aero_helmet_tail_cm head_length_cm|"
    "a:positive:aero_helmet_tail_cm,b:positive:head_length_cm|-|"
    "helmet_aero helmet_standard a>=b|tail_ratio=v.quantize(a / b, '0.001')|"
    "Aero helmet tail length against head length.",
    "running-shorts-split|shorts_split_cm thigh_cm|"
    "a:decimal:shorts_split_cm,b:positive:thigh_cm|-|split_ample split_limited a>=8|"
    "split_share_pct=pct(a, b)|Shorts side split length proportion of thigh.",
    "running-cap-brim|cap_brim_cm face_width_cm|"
    "a:positive:cap_brim_cm,b:positive:face_width_cm|-|brim_shades brim_narrow a>=b/2|"
    "brim_ratio=v.quantize(a / b, '0.001')|Running cap brim shade proportion.",
    "running-gel-belt|belt_pocket_count:i gels:i|"
    "a:positive_int+dec:belt_pocket_count,b:positive_int+dec:gels|-|"
    "gels_carried gels_short a>=b|margin=a - b|"
    "Gel belt pocket provision against gels carried.",
    "running-reflective-area|reflective_area_cm2 required_cm2|"
    "a:decimal:reflective_area_cm2,b:positive:required_cm2|-|visible_held visible_low a>=b|"
    "margin_cm2=v.quantize(a - b, '0.1')|"
    "Reflective area against night visibility requirement.",
    "badminton-shoe-grip|shoe_grip required_grip|"
    "a:decimal:shoe_grip,b:positive:required_grip|-|grip_held grip_slips a>=b|"
    "margin=v.quantize(a - b, '0.001')|Court shoe grip coefficient against requirement.",
    "cycling-chamois-comfort|chamois_thickness_mm ride_hours|"
    "thickness:positive:chamois_thickness_mm,hours:positive:ride_hours|-|chamois_endurance "
    "chamois_standard thickness >= 12 and hours >= 4|mm_per_hour=v.quantize(thickness / hours, "
    "'0.01')|Chamois pad thickness against ride duration comfort..",
    "cycling-jersey-pockets|jersey_pocket_count:i pocket_depth_cm|"
    "pockets:positive_int:jersey_pocket_count,depth:positive:pocket_depth_cm|-|pockets_ample "
    "pockets_limited pockets >= 3 and depth >= 14|total_depth_cm=v.quantize(depth * pockets, "
    "'0.1')|Rear jersey pocket provision and depth..",
    "yoga-block-support|block_height_cm flexibility_cm|block:positive:block_height_cm,"
    "flexibility:decimal:flexibility_cm|-|block_supports block_low block + flexibility >= 20|"
    "combined_cm=v.quantize(block + flexibility, '0.1')|Block height compensating flexibility "
    "shortfall..",
    "yoga-pose-pace|class_minutes:i poses:i|minutes:positive_int:class_minutes,"
    "poses:positive_int:poses|pace=Decimal(minutes) / poses|pace_flowing pace_held pace <= 2|"
    "minutes_per_pose=v.quantize(pace, '0.01')|Minutes per pose across the class sequence..",
    "rowing-seat-pad|seat_pad_thickness_mm rowing_minutes:i|"
    "thickness:positive:seat_pad_thickness_mm,minutes:positive_int:rowing_minutes|-|"
    "seat_cushioned seat_hard thickness >= 10|mm_per_hour=v.quantize(thickness * 60 / minutes, "
    "'0.01')|Seat pad thickness against outing duration comfort..",
    "rowing-thermal-top|thermal_top_gsm:i air_temp_c:s|gsm:positive_int:thermal_top_gsm,"
    "temp:decimal:air_temp_c|-|thermal_held thermal_cold gsm >= 200 or temp >= 15|gsm=gsm;"
    "air_temp_c=v.quantize(temp, '0.1')|Thermal top weight against air temperature class..",
    "rowing-stroke-volume|stroke_rate_spm:i outing_minutes:i|rate:positive_int:stroke_rate_spm,"
    "minutes:positive_int:outing_minutes|total=rate * minutes|volume_high volume_standard "
    "total >= 2000|total_strokes=total|Total strokes across the outing at stated rate..",
    "triathlon-wetsuit-thickness|wetsuit_thickness_mm water_temp_c|"
    "thickness:positive:wetsuit_thickness_mm,temp:decimal:water_temp_c|-|wetsuit_warm "
    "wetsuit_cold thickness >= 4 or temp >= 18|thickness_mm=v.quantize(thickness, '0.1')|"
    "Triathlon wetsuit thickness against water temperature..",
    "triathlon-transition-time|transition_seconds:i allowed_seconds:i|"
    "seconds:positive_int:transition_seconds,allowed:positive_int:allowed_seconds|-|"
    "transition_fast transition_slow seconds <= allowed|margin_seconds=allowed - seconds|"
    "Transition time against the target allowance..",
    "triathlon-swim-cap|swim_cap_circumference_cm head_circumference_cm|"
    "cap:positive:swim_cap_circumference_cm,head:positive:head_circumference_cm|-|cap_grips "
    "cap_slips cap <= head|margin_cm=v.quantize(head - cap, '0.1')|Swim cap circumference grip "
    "over the head..",
    "triathlon-nutrition-rate|nutrition_gels:i race_hours|gels:positive_int:nutrition_gels,"
    "hours:positive:race_hours|rate=Decimal(gels) / hours|nutrition_ample nutrition_light rate "
    ">= 2|gels_per_hour=v.quantize(rate, '0.01')|Gel intake rate per race hour..",
    "running-shoe-drop|shoe_drop_mm required_drop_mm|drop:decimal:shoe_drop_mm,"
    "required:positive:required_drop_mm|-|drop_matched drop_off abs(drop - required) <= 2|"
    "margin_mm=v.quantize(drop - required, '0.01')|Shoe heel-to-toe drop against runner "
    "requirement..",
    "running-singlet-weight|singlet_weight_g body_weight_kg|garment:positive:singlet_weight_g,"
    "body:positive:body_weight_kg|share=pct(garment, body * 1000)|singlet_light singlet_heavy "
    "share <= Decimal('0.2')|share_pct=share|Singlet weight share of body weight..",
    "running-sock-cushion|sock_cushion_mm distance_km|cushion:positive:sock_cushion_mm,"
    "distance:positive:distance_km|-|cushion_held cushion_thin cushion >= 3 or distance <= 10|"
    "mm_per_10km=v.quantize(cushion * 10 / distance, '0.01')|Sock cushioning thickness against "
    "race distance..",
    "badminton-sock-cushion|sock_cushion_mm court_hours|cushion:positive:sock_cushion_mm,"
    "hours:positive:court_hours|-|cushion_held cushion_thin cushion >= 3 or hours <= 2|"
    "mm_per_hour=v.quantize(cushion / hours, '0.01')|Sock cushioning thickness against court "
    "hours..",
)

CYCLING_ERGONOMICS_CALCS: tuple[Calc, ...] = C.calcs
