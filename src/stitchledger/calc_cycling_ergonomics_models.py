"""Cycling and court ergonomics arithmetic split from ergonomics models."""

from __future__ import annotations

from stitchledger.engine import Comparison, comparison_rows

CYCLING_ERGONOMICS_CALCS = comparison_rows(
    "quality",
    Comparison(
        name="cycling-leg-gripper",
        params="leg_gripper_cn required_cn",
        held="gripper_holds",
        low="gripper_slips",
        test="a>=b",
        field="margin_cn~0.1=a - b",
        summary="Leg gripper force against ride-up resistance.",
    ),
    Comparison(
        name="yoga-strap-reach",
        params="strap_length_cm reach_cm",
        held="strap_reaches",
        low="strap_short",
        test="a>=b",
        field="margin_cm~0.1=a - b",
        summary="Yoga strap length against reach extension need.",
    ),
    Comparison(
        name="yoga-bolster-support",
        params="bolster_length_cm spine_cm",
        held="bolster_supports",
        low="bolster_short",
        test="a>=b",
        field="margin_cm~0.1=a - b",
        summary="Bolster length against spine support length.",
    ),
    Comparison(
        name="rowing-oar-grip",
        params="glove_grip_cn oar_tension_cn",
        held="oar_held",
        low="oar_slips",
        test="a>=b",
        field="margin_cn~0.1=a - b",
        summary="Glove grip against oar handle tension.",
    ),
    Comparison(
        name="triathlon-race-belt",
        params="race_belt_length_cm waist_cm",
        held="belt_fits",
        low="belt_tight",
        test="a>=b",
        field="ease_cm~0.1=a - b",
        summary="Race belt length ease over waist.",
    ),
    Comparison(
        name="badminton-wristband",
        params="wristband_absorbency_ml sweat_ml",
        held="wristband_holds",
        low="wristband_saturated",
        test="a>=b",
        field="margin_ml~0.1=a - b",
        summary="Wristband absorbency against match sweat volume.",
    ),
    Comparison(
        name="badminton-headband",
        params="headband_absorbency_ml sweat_ml",
        held="headband_holds",
        low="headband_saturated",
        test="a>=b",
        field="margin_ml~0.1=a - b",
        summary="Headband absorbency against match sweat volume.",
    ),
    Comparison(
        name="cycling-sleeve-length",
        params="sleeve_length_cm arm_length_cm",
        held="sleeve_aero",
        low="sleeve_short",
        test="a>=b*0.8",
        field="sleeve_share_pct=pct(a, b)",
        summary="Aero sleeve length against arm length.",
    ),
    Comparison(
        name="cycling-jersey-zip",
        params="zip_length_cm torso_cm",
        held="zip_full",
        low="zip_partial",
        test="a>=b*0.9",
        field="zip_share_pct=pct(a, b)",
        summary="Full-length zip share of torso for ventilation.",
    ),
    Comparison(
        name="cycling-shorts-inseam",
        params="shorts_inseam_cm thigh_cm",
        held="inseam_long",
        low="inseam_short",
        test="a>=b*0.7",
        field="inseam_share_pct=pct(a, b)",
        summary="Shorts inseam proportion of thigh length.",
    ),
    Comparison(
        name="rowing-shorts-inseam",
        params="shorts_inseam_cm thigh_cm",
        held="inseam_long",
        low="inseam_short",
        test="a>=b*0.7",
        field="inseam_share_pct=pct(a, b)",
        summary="Rowing shorts inseam proportion of thigh.",
    ),
    Comparison(
        name="badminton-shorts-length",
        params="shorts_length_cm thigh_cm",
        held="shorts_classic",
        low="shorts_short",
        test="a>=b*0.8",
        field="shorts_share_pct=pct(a, b)",
        summary="Badminton shorts length proportion of thigh.",
    ),
    Comparison(
        name="badminton-skirt-length",
        params="skirt_length_cm thigh_cm",
        held="skirt_classic",
        low="skirt_short",
        test="a>=b*0.8",
        field="skirt_share_pct=pct(a, b)",
        summary="Badminton skirt length proportion of thigh.",
    ),
    Comparison(
        name="yoga-legging-stretch",
        params="legging_stretch_bp:bp required_bp:bp",
        held="stretch_held",
        low="stretch_restricts",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Legging four-way stretch against pose requirement.",
    ),
    Comparison(
        name="yoga-top-stay",
        params="top_stay_bp:bp required_bp:bp",
        held="top_stays",
        low="top_slides",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Top stay-put share in inversions against requirement.",
    ),
    Comparison(
        name="yoga-grip-socks",
        params="grip_socks_bp:bp required_bp:bp",
        held="grip_held",
        low="grip_slips",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Grip sock traction share against studio requirement.",
    ),
    Comparison(
        name="rowing-unisuit-stretch",
        params="unisuit_stretch_bp:bp required_bp:bp",
        held="stroke_free",
        low="stroke_restricted",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Unisuit stretch against stroke movement requirement.",
    ),
    Comparison(
        name="running-arm-sleeve",
        params="arm_sleeve_compression_bp:bp required_bp:bp",
        held="compression_held",
        low="compression_light",
        test="a>=b",
        field="margin_bp=a - b",
        summary="Arm sleeve compression against requirement.",
    ),
    Comparison(
        name="badminton-shirt-weight",
        params="shirt_weight_g body_weight_kg",
        held="shirt_light",
        low="shirt_heavy",
        test="a<=b*2",
        field="g_per_kg~0.01=a / b",
        summary="Badminton shirt weight in grams per kilogram of body weight.",
    ),
    Comparison(
        name="badminton-kit-weight",
        params="kit_weight_g body_weight_kg",
        held="kit_light",
        low="kit_heavy",
        test="a<=b*6",
        field="g_per_kg~0.01=a / b",
        summary="Badminton kit weight in grams per kilogram of body weight.",
    ),
    Comparison(
        name="cycling-bib-strap",
        params="bib_strap_width_cm torso_cm",
        held="strap_wide",
        low="strap_narrow",
        test="a>=5",
        field="strap_share_pct=pct(a, b)",
        summary="Bib strap width proportion for shoulder comfort.",
    ),
    Comparison(
        name="cycling-reflective-area",
        params="reflective_area_cm2 required_cm2",
        reads="decimal positive",
        held="visible_held",
        low="visible_low",
        test="a>=b",
        field="margin_cm2~0.1=a - b",
        summary="Reflective area on the kit against night visibility.",
    ),
    Comparison(
        name="yoga-mat-cushioning",
        params="mat_thickness_mm joint_load_kg",
        held="mat_cushioned",
        low="mat_thin",
        test="a>=6",
        field="mm_per_kg~0.001=a / b",
        summary="Mat thickness cushioning against joint load.",
    ),
    Comparison(
        name="rowing-splash-top",
        params="splash_top_head_mm:i required_mm:i",
        held="splash_held",
        low="splash_leaks",
        test="a>=b",
        field="margin_mm=a - b",
        summary="Splash top water resistance against requirement.",
    ),
    Comparison(
        name="rowing-visor-shade",
        params="visor_brim_cm face_width_cm",
        held="visor_shades",
        low="visor_narrow",
        test="a>=b/2",
        field="brim_ratio~0.001=a / b",
        summary="Rowing visor brim shade proportion.",
    ),
    Comparison(
        name="triathlon-gel-pockets",
        params="trisuit_pocket_count:i gels:i",
        held="gels_carried",
        low="gels_short",
        test="a>=b",
        field="margin=a - b",
        summary="Trisuit gel pocket provision against gels carried.",
    ),
    Comparison(
        name="triathlon-elastic-laces",
        params="shoe_elastic_laces:i transition_saving_seconds:i",
        reads="nonnegative_int+dec nonnegative_int+dec",
        held="laces_fitted",
        low="laces_standard",
        test="a>=2",
        field="saving_seconds=b",
        summary="Elastic lace provision and transition saving.",
    ),
    Comparison(
        name="triathlon-aero-helmet",
        params="aero_helmet_tail_cm head_length_cm",
        held="helmet_aero",
        low="helmet_standard",
        test="a>=b",
        field="tail_ratio~0.001=a / b",
        summary="Aero helmet tail length against head length.",
    ),
    Comparison(
        name="running-shorts-split",
        params="shorts_split_cm thigh_cm",
        reads="decimal positive",
        held="split_ample",
        low="split_limited",
        test="a>=8",
        field="split_share_pct=pct(a, b)",
        summary="Shorts side split length proportion of thigh.",
    ),
    Comparison(
        name="running-cap-brim",
        params="cap_brim_cm face_width_cm",
        held="brim_shades",
        low="brim_narrow",
        test="a>=b/2",
        field="brim_ratio~0.001=a / b",
        summary="Running cap brim shade proportion.",
    ),
    Comparison(
        name="running-gel-belt",
        params="belt_pocket_count:i gels:i",
        held="gels_carried",
        low="gels_short",
        test="a>=b",
        field="margin=a - b",
        summary="Gel belt pocket provision against gels carried.",
    ),
    Comparison(
        name="running-reflective-area",
        params="reflective_area_cm2 required_cm2",
        reads="decimal positive",
        held="visible_held",
        low="visible_low",
        test="a>=b",
        field="margin_cm2~0.1=a - b",
        summary="Reflective area against night visibility requirement.",
    ),
    Comparison(
        name="badminton-shoe-grip",
        params="shoe_grip required_grip",
        reads="decimal positive",
        held="grip_held",
        low="grip_slips",
        test="a>=b",
        field="margin~0.001=a - b",
        summary="Court shoe grip coefficient against requirement.",
    ),
    "cycling-chamois-comfort|chamois_thickness_mm ride_hours|thickness:positive,"
    "hours:positive|-|chamois_endurance chamois_standard thickness >= 12 and hours >= "
    "4|mm_per_hour~0.01=thickness / hours|Chamois pad thickness against ride duration "
    "comfort..",
    "cycling-jersey-pockets|jersey_pocket_count:i pocket_depth_cm|pockets:positive_int,"
    "depth:positive|-|pockets_ample pockets_limited pockets >= 3 and depth >= 14|"
    "total_depth_cm~0.1=depth * pockets|Rear jersey pocket provision and depth..",
    "yoga-block-support|block_height_cm flexibility_cm|block:positive,"
    "flexibility:decimal|-|block_supports block_low block + flexibility >= 20|"
    "combined_cm~0.1=block + flexibility|Block height compensating flexibility "
    "shortfall..",
    "yoga-pose-pace|class_minutes:i poses:i|minutes:positive_int,poses:positive_int|"
    "pace=Decimal(minutes) / poses|pace_flowing pace_held pace <= 2|"
    "minutes_per_pose~0.01=pace|Minutes per pose across the class sequence..",
    "rowing-seat-pad|seat_pad_thickness_mm rowing_minutes:i|thickness:positive,"
    "minutes:positive_int|-|seat_cushioned seat_hard thickness >= 10|"
    "mm_per_hour~0.01=thickness * 60 / minutes|Seat pad thickness against outing "
    "duration comfort..",
    "rowing-thermal-top|thermal_top_gsm:i air_temp_c:s|gsm:positive_int,temp:decimal|-|"
    "thermal_held thermal_cold gsm >= 200 or temp >= 15|gsm=gsm;air_temp_c~0.1=temp|"
    "Thermal top weight against air temperature class..",
    "rowing-stroke-volume|stroke_rate_spm:i outing_minutes:i|rate:positive_int,"
    "minutes:positive_int|total=rate * minutes|volume_high volume_standard total >= "
    "2000|total_strokes=total|Total strokes across the outing at stated rate..",
    "triathlon-wetsuit-thickness|wetsuit_thickness_mm water_temp_c|thickness:positive,"
    "temp:decimal|-|wetsuit_warm wetsuit_cold thickness >= 4 or temp >= 18|"
    "thickness_mm~0.1=thickness|Triathlon wetsuit thickness against water temperature..",
    "triathlon-transition-time|transition_seconds:i allowed_seconds:i|"
    "seconds:positive_int,allowed:positive_int|-|transition_fast transition_slow "
    "seconds <= allowed|margin_seconds=allowed - seconds|Transition time against the "
    "target allowance..",
    "triathlon-swim-cap|swim_cap_circumference_cm head_circumference_cm|cap:positive,"
    "head:positive|-|cap_grips cap_slips cap <= head|margin_cm~0.1=head - cap|Swim cap "
    "circumference grip over the head..",
    "triathlon-nutrition-rate|nutrition_gels:i race_hours|gels:positive_int,"
    "hours:positive|rate=Decimal(gels) / hours|nutrition_ample nutrition_light rate >= "
    "2|gels_per_hour~0.01=rate|Gel intake rate per race hour..",
    "running-shoe-drop|shoe_drop_mm required_drop_mm|drop:decimal,required:positive|-|"
    "drop_matched drop_off abs(drop - required) <= 2|margin_mm~0.01=drop - required|"
    "Shoe heel-to-toe drop against runner requirement..",
    "running-singlet-weight|singlet_weight_g body_weight_kg|garment:positive,"
    "body:positive|share=pct(garment, body * 1000)|singlet_light singlet_heavy share "
    "<= Decimal('0.2')|share_pct=share|Singlet weight share of body weight..",
    "running-sock-cushion|sock_cushion_mm distance_km|cushion:positive,"
    "distance:positive|-|cushion_held cushion_thin cushion >= 3 or distance <= 10|"
    "mm_per_10km~0.01=cushion * 10 / distance|Sock cushioning thickness against race "
    "distance..",
    "badminton-sock-cushion|sock_cushion_mm court_hours|cushion:positive,"
    "hours:positive|-|cushion_held cushion_thin cushion >= 3 or hours <= 2|"
    "mm_per_hour~0.01=cushion / hours|Sock cushioning thickness against court hours..",
)
