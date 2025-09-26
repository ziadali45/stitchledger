"""Cycling and court ergonomics arithmetic split from ergonomics models."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct

C = grouped("quality")


@C("chamois_thickness_mm ride_hours")
def cycling_chamois_comfort(values: Values) -> CalcResult:
    """Chamois pad thickness against ride duration comfort."""
    thickness = values.positive("chamois_thickness_mm")
    hours = values.positive("ride_hours")
    return "chamois_endurance" if thickness >= 12 and hours >= 4 else "chamois_standard", {
        "mm_per_hour": v.quantize(thickness / hours, "0.01")
    }


@C("jersey_pocket_count:i pocket_depth_cm")
def cycling_jersey_pockets(values: Values) -> CalcResult:
    """Rear jersey pocket provision and depth."""
    pockets = values.positive_int("jersey_pocket_count")
    depth = values.positive("pocket_depth_cm")
    return "pockets_ample" if pockets >= 3 and depth >= 14 else "pockets_limited", {
        "total_depth_cm": v.quantize(depth * pockets, "0.1")
    }


@C("block_height_cm flexibility_cm")
def yoga_block_support(values: Values) -> CalcResult:
    """Block height compensating flexibility shortfall."""
    block = values.positive("block_height_cm")
    flexibility = values.decimal("flexibility_cm")
    return "block_supports" if block + flexibility >= 20 else "block_low", {
        "combined_cm": v.quantize(block + flexibility, "0.1")
    }


@C("class_minutes:i poses:i")
def yoga_pose_pace(values: Values) -> CalcResult:
    """Minutes per pose across the class sequence."""
    minutes = values.positive_int("class_minutes")
    poses = values.positive_int("poses")
    pace = Decimal(minutes) / poses
    return "pace_flowing" if pace <= 2 else "pace_held", {
        "minutes_per_pose": v.quantize(pace, "0.01")
    }


@C("seat_pad_thickness_mm rowing_minutes:i")
def rowing_seat_pad(values: Values) -> CalcResult:
    """Seat pad thickness against outing duration comfort."""
    thickness = values.positive("seat_pad_thickness_mm")
    minutes = values.positive_int("rowing_minutes")
    return "seat_cushioned" if thickness >= 10 else "seat_hard", {
        "mm_per_hour": v.quantize(thickness * 60 / minutes, "0.01")
    }


@C("thermal_top_gsm:i air_temp_c:s")
def rowing_thermal_top(values: Values) -> CalcResult:
    """Thermal top weight against air temperature class."""
    gsm = values.positive_int("thermal_top_gsm")
    temp = values.decimal("air_temp_c")
    return "thermal_held" if gsm >= 200 or temp >= 15 else "thermal_cold", {
        "gsm": gsm,
        "air_temp_c": v.quantize(temp, "0.1"),
    }


@C("stroke_rate_spm:i outing_minutes:i")
def rowing_stroke_volume(values: Values) -> CalcResult:
    """Total strokes across the outing at stated rate."""
    rate = values.positive_int("stroke_rate_spm")
    minutes = values.positive_int("outing_minutes")
    total = rate * minutes
    return "volume_high" if total >= 2000 else "volume_standard", {"total_strokes": total}


@C("wetsuit_thickness_mm water_temp_c")
def triathlon_wetsuit_thickness(values: Values) -> CalcResult:
    """Triathlon wetsuit thickness against water temperature."""
    thickness = values.positive("wetsuit_thickness_mm")
    temp = values.decimal("water_temp_c")
    return "wetsuit_warm" if thickness >= 4 or temp >= 18 else "wetsuit_cold", {
        "thickness_mm": v.quantize(thickness, "0.1")
    }


@C("transition_seconds:i allowed_seconds:i")
def triathlon_transition_time(values: Values) -> CalcResult:
    """Transition time against the target allowance."""
    seconds = values.positive_int("transition_seconds")
    allowed = values.positive_int("allowed_seconds")
    return "transition_fast" if seconds <= allowed else "transition_slow", {
        "margin_seconds": allowed - seconds
    }


@C("swim_cap_circumference_cm head_circumference_cm")
def triathlon_swim_cap(values: Values) -> CalcResult:
    """Swim cap circumference grip over the head."""
    cap = values.positive("swim_cap_circumference_cm")
    head = values.positive("head_circumference_cm")
    return "cap_grips" if cap <= head else "cap_slips", {"margin_cm": v.quantize(head - cap, "0.1")}


@C("nutrition_gels:i race_hours")
def triathlon_nutrition_rate(values: Values) -> CalcResult:
    """Gel intake rate per race hour."""
    gels = values.positive_int("nutrition_gels")
    hours = values.positive("race_hours")
    rate = Decimal(gels) / hours
    return "nutrition_ample" if rate >= 2 else "nutrition_light", {
        "gels_per_hour": v.quantize(rate, "0.01")
    }


@C("shoe_drop_mm required_drop_mm")
def running_shoe_drop(values: Values) -> CalcResult:
    """Shoe heel-to-toe drop against runner requirement."""
    drop = values.decimal("shoe_drop_mm")
    required = values.positive("required_drop_mm")
    return "drop_matched" if abs(drop - required) <= 2 else "drop_off", {
        "margin_mm": v.quantize(drop - required, "0.01")
    }


@C("singlet_weight_g body_weight_kg")
def running_singlet_weight(values: Values) -> CalcResult:
    """Singlet weight share of body weight."""
    garment = values.positive("singlet_weight_g")
    body = values.positive("body_weight_kg")
    share = pct(garment, body * 1000)
    return "singlet_light" if share <= Decimal("0.2") else "singlet_heavy", {"share_pct": share}


@C("sock_cushion_mm distance_km")
def running_sock_cushion(values: Values) -> CalcResult:
    """Sock cushioning thickness against race distance."""
    cushion = values.positive("sock_cushion_mm")
    distance = values.positive("distance_km")
    return "cushion_held" if cushion >= 3 or distance <= 10 else "cushion_thin", {
        "mm_per_10km": v.quantize(cushion * 10 / distance, "0.01")
    }


@C("sock_cushion_mm court_hours")
def badminton_sock_cushion(values: Values) -> CalcResult:
    """Sock cushioning thickness against court hours."""
    cushion = values.positive("sock_cushion_mm")
    hours = values.positive("court_hours")
    return "cushion_held" if cushion >= 3 or hours <= 2 else "cushion_thin", {
        "mm_per_hour": v.quantize(cushion / hours, "0.01")
    }


C.margins(
    "cycling-leg-gripper|leg_gripper_cn required_cn|"
    "gripper_holds|gripper_slips|margin_cn|0.1|"
    "Leg gripper force against ride-up resistance.",
    "yoga-strap-reach|strap_length_cm reach_cm|"
    "strap_reaches|strap_short|margin_cm|0.1|"
    "Yoga strap length against reach extension need.",
    "yoga-bolster-support|bolster_length_cm spine_cm|"
    "bolster_supports|bolster_short|margin_cm|0.1|"
    "Bolster length against spine support length.",
    "rowing-oar-grip|glove_grip_cn oar_tension_cn|"
    "oar_held|oar_slips|margin_cn|0.1|"
    "Glove grip against oar handle tension.",
    "triathlon-race-belt|race_belt_length_cm waist_cm|"
    "belt_fits|belt_tight|ease_cm|0.1|"
    "Race belt length ease over waist.",
    "badminton-wristband|wristband_absorbency_ml sweat_ml|"
    "wristband_holds|wristband_saturated|margin_ml|0.1|"
    "Wristband absorbency against match sweat volume.",
    "badminton-headband|headband_absorbency_ml sweat_ml|"
    "headband_holds|headband_saturated|margin_ml|0.1|"
    "Headband absorbency against match sweat volume.",
)


C.shares(
    "cycling-sleeve-length|sleeve_length_cm arm_length_cm|"
    "0.8|sleeve_aero|sleeve_short|sleeve_share_pct|"
    "Aero sleeve length against arm length.",
    "cycling-jersey-zip|zip_length_cm torso_cm|"
    "0.9|zip_full|zip_partial|zip_share_pct|"
    "Full-length zip share of torso for ventilation.",
    "cycling-shorts-inseam|shorts_inseam_cm thigh_cm|"
    "0.7|inseam_long|inseam_short|inseam_share_pct|"
    "Shorts inseam proportion of thigh length.",
    "rowing-shorts-inseam|shorts_inseam_cm thigh_cm|"
    "0.7|inseam_long|inseam_short|inseam_share_pct|"
    "Rowing shorts inseam proportion of thigh.",
    "badminton-shorts-length|shorts_length_cm thigh_cm|"
    "0.8|shorts_classic|shorts_short|shorts_share_pct|"
    "Badminton shorts length proportion of thigh.",
    "badminton-skirt-length|skirt_length_cm thigh_cm|"
    "0.8|skirt_classic|skirt_short|skirt_share_pct|"
    "Badminton skirt length proportion of thigh.",
)


C.bps(
    "yoga-legging-stretch|legging_stretch_bp:bp required_bp:bp|"
    "stretch_held|stretch_restricts|"
    "Legging four-way stretch against pose requirement.",
    "yoga-top-stay|top_stay_bp:bp required_bp:bp|"
    "top_stays|top_slides|"
    "Top stay-put share in inversions against requirement.",
    "yoga-grip-socks|grip_socks_bp:bp required_bp:bp|"
    "grip_held|grip_slips|"
    "Grip sock traction share against studio requirement.",
    "rowing-unisuit-stretch|unisuit_stretch_bp:bp required_bp:bp|"
    "stroke_free|stroke_restricted|"
    "Unisuit stretch against stroke movement requirement.",
    "running-arm-sleeve|arm_sleeve_compression_bp:bp required_bp:bp|"
    "compression_held|compression_light|"
    "Arm sleeve compression against requirement.",
)


C.per_kgs(
    "badminton-shirt-weight|shirt_weight_g body_weight_kg|"
    "2|shirt_light|shirt_heavy|"
    "Badminton shirt weight in grams per kilogram of body weight.",
    "badminton-kit-weight|kit_weight_g body_weight_kg|"
    "6|kit_light|kit_heavy|"
    "Badminton kit weight in grams per kilogram of body weight.",
)


C.pairs(
    "cycling-bib-strap|bib_strap_width_cm torso_cm|positive,positive|"
    "strap_wide strap_narrow a>=5|strap_share_pct pct -|"
    "Bib strap width proportion for shoulder comfort.",
    "cycling-reflective-area|reflective_area_cm2 required_cm2|decimal,positive|"
    "visible_held visible_low a>=b|margin_cm2 diff 0.1|"
    "Reflective area on the kit against night visibility.",
    "yoga-mat-cushioning|mat_thickness_mm joint_load_kg|positive,positive|"
    "mat_cushioned mat_thin a>=6|mm_per_kg ratio 0.001|"
    "Mat thickness cushioning against joint load.",
    "rowing-splash-top|splash_top_head_mm:i required_mm:i|positive_int,positive_int|"
    "splash_held splash_leaks a>=b|margin_mm diff -|"
    "Splash top water resistance against requirement.",
    "rowing-visor-shade|visor_brim_cm face_width_cm|positive,positive|"
    "visor_shades visor_narrow a>=b/2|brim_ratio ratio 0.001|"
    "Rowing visor brim shade proportion.",
    "triathlon-gel-pockets|trisuit_pocket_count:i gels:i|positive_int,positive_int|"
    "gels_carried gels_short a>=b|margin diff -|"
    "Trisuit gel pocket provision against gels carried.",
    "triathlon-elastic-laces|shoe_elastic_laces:i transition_saving_seconds:i|"
    "nonnegative_int,nonnegative_int|laces_fitted laces_standard a>=2|"
    "saving_seconds second -|"
    "Elastic lace provision and transition saving.",
    "triathlon-aero-helmet|aero_helmet_tail_cm head_length_cm|positive,positive|"
    "helmet_aero helmet_standard a>=b|tail_ratio ratio 0.001|"
    "Aero helmet tail length against head length.",
    "running-shorts-split|shorts_split_cm thigh_cm|decimal,positive|"
    "split_ample split_limited a>=8|split_share_pct pct -|"
    "Shorts side split length proportion of thigh.",
    "running-cap-brim|cap_brim_cm face_width_cm|positive,positive|"
    "brim_shades brim_narrow a>=b/2|brim_ratio ratio 0.001|"
    "Running cap brim shade proportion.",
    "running-gel-belt|belt_pocket_count:i gels:i|positive_int,positive_int|"
    "gels_carried gels_short a>=b|margin diff -|"
    "Gel belt pocket provision against gels carried.",
    "running-reflective-area|reflective_area_cm2 required_cm2|decimal,positive|"
    "visible_held visible_low a>=b|margin_cm2 diff 0.1|"
    "Reflective area against night visibility requirement.",
    "badminton-shoe-grip|shoe_grip required_grip|decimal,positive|grip_held grip_slips a>=b|"
    "margin diff 0.001|"
    "Court shoe grip coefficient against requirement.",
)

CYCLING_ERGONOMICS_CALCS: tuple[Calc, ...] = C.calcs
