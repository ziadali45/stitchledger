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


@C("bib_strap_width_cm torso_cm")
def cycling_bib_strap(values: Values) -> CalcResult:
    """Bib strap width proportion for shoulder comfort."""
    strap = values.positive("bib_strap_width_cm")
    torso = values.positive("torso_cm")
    return "strap_wide" if strap >= 5 else "strap_narrow", {"strap_share_pct": pct(strap, torso)}


@C("leg_gripper_cn required_cn")
def cycling_leg_gripper(values: Values) -> CalcResult:
    """Leg gripper force against ride-up resistance."""
    grip = values.positive("leg_gripper_cn")
    required = values.positive("required_cn")
    return "gripper_holds" if grip >= required else "gripper_slips", {
        "margin_cn": v.quantize(grip - required, "0.1")
    }


@C("reflective_area_cm2 required_cm2")
def cycling_reflective_area(values: Values) -> CalcResult:
    """Reflective area on the kit against night visibility."""
    area = values.decimal("reflective_area_cm2")
    required = values.positive("required_cm2")
    return "visible_held" if area >= required else "visible_low", {
        "margin_cm2": v.quantize(area - required, "0.1")
    }


@C("sleeve_length_cm arm_length_cm")
def cycling_sleeve_length(values: Values) -> CalcResult:
    """Aero sleeve length against arm length."""
    sleeve = values.positive("sleeve_length_cm")
    arm = values.positive("arm_length_cm")
    return "sleeve_aero" if sleeve >= arm * Decimal("0.8") else "sleeve_short", {
        "sleeve_share_pct": pct(sleeve, arm)
    }


@C("zip_length_cm torso_cm")
def cycling_jersey_zip(values: Values) -> CalcResult:
    """Full-length zip share of torso for ventilation."""
    zip_cm = values.positive("zip_length_cm")
    torso = values.positive("torso_cm")
    return "zip_full" if zip_cm >= torso * Decimal("0.9") else "zip_partial", {
        "zip_share_pct": pct(zip_cm, torso)
    }


@C("shorts_inseam_cm thigh_cm")
def cycling_shorts_inseam(values: Values) -> CalcResult:
    """Shorts inseam proportion of thigh length."""
    inseam = values.positive("shorts_inseam_cm")
    thigh = values.positive("thigh_cm")
    return "inseam_long" if inseam >= thigh * Decimal("0.7") else "inseam_short", {
        "inseam_share_pct": pct(inseam, thigh)
    }


@C("mat_thickness_mm joint_load_kg")
def yoga_mat_cushioning(values: Values) -> CalcResult:
    """Mat thickness cushioning against joint load."""
    thickness = values.positive("mat_thickness_mm")
    load = values.positive("joint_load_kg")
    return "mat_cushioned" if thickness >= 6 else "mat_thin", {
        "mm_per_kg": v.quantize(thickness / load, "0.001")
    }


@C("legging_stretch_bp:bp required_bp:bp")
def yoga_legging_stretch(values: Values) -> CalcResult:
    """Legging four-way stretch against pose requirement."""
    stretch = values.integer("legging_stretch_bp")
    required = values.integer("required_bp")
    return "stretch_held" if stretch >= required else "stretch_restricts", {
        "margin_bp": stretch - required
    }


@C("strap_length_cm reach_cm")
def yoga_strap_reach(values: Values) -> CalcResult:
    """Yoga strap length against reach extension need."""
    strap = values.positive("strap_length_cm")
    reach = values.positive("reach_cm")
    return "strap_reaches" if strap >= reach else "strap_short", {
        "margin_cm": v.quantize(strap - reach, "0.1")
    }


@C("block_height_cm flexibility_cm")
def yoga_block_support(values: Values) -> CalcResult:
    """Block height compensating flexibility shortfall."""
    block = values.positive("block_height_cm")
    flexibility = values.decimal("flexibility_cm")
    return "block_supports" if block + flexibility >= 20 else "block_low", {
        "combined_cm": v.quantize(block + flexibility, "0.1")
    }


@C("top_stay_bp:bp required_bp:bp")
def yoga_top_stay(values: Values) -> CalcResult:
    """Top stay-put share in inversions against requirement."""
    stay = values.integer("top_stay_bp")
    required = values.integer("required_bp")
    return "top_stays" if stay >= required else "top_slides", {"margin_bp": stay - required}


@C("grip_socks_bp:bp required_bp:bp")
def yoga_grip_socks(values: Values) -> CalcResult:
    """Grip sock traction share against studio requirement."""
    grip = values.integer("grip_socks_bp")
    required = values.integer("required_bp")
    return "grip_held" if grip >= required else "grip_slips", {"margin_bp": grip - required}


@C("bolster_length_cm spine_cm")
def yoga_bolster_support(values: Values) -> CalcResult:
    """Bolster length against spine support length."""
    bolster = values.positive("bolster_length_cm")
    spine = values.positive("spine_cm")
    return "bolster_supports" if bolster >= spine else "bolster_short", {
        "margin_cm": v.quantize(bolster - spine, "0.1")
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


@C("unisuit_stretch_bp:bp required_bp:bp")
def rowing_unisuit_stretch(values: Values) -> CalcResult:
    """Unisuit stretch against stroke movement requirement."""
    stretch = values.integer("unisuit_stretch_bp")
    required = values.integer("required_bp")
    return "stroke_free" if stretch >= required else "stroke_restricted", {
        "margin_bp": stretch - required
    }


@C("seat_pad_thickness_mm rowing_minutes:i")
def rowing_seat_pad(values: Values) -> CalcResult:
    """Seat pad thickness against outing duration comfort."""
    thickness = values.positive("seat_pad_thickness_mm")
    minutes = values.positive_int("rowing_minutes")
    return "seat_cushioned" if thickness >= 10 else "seat_hard", {
        "mm_per_hour": v.quantize(thickness * 60 / minutes, "0.01")
    }


@C("splash_top_head_mm:i required_mm:i")
def rowing_splash_top(values: Values) -> CalcResult:
    """Splash top water resistance against requirement."""
    head = values.positive_int("splash_top_head_mm")
    required = values.positive_int("required_mm")
    return "splash_held" if head >= required else "splash_leaks", {"margin_mm": head - required}


@C("glove_grip_cn oar_tension_cn")
def rowing_oar_grip(values: Values) -> CalcResult:
    """Glove grip against oar handle tension."""
    grip = values.positive("glove_grip_cn")
    tension = values.positive("oar_tension_cn")
    return "oar_held" if grip >= tension else "oar_slips", {
        "margin_cn": v.quantize(grip - tension, "0.1")
    }


@C("visor_brim_cm face_width_cm")
def rowing_visor_shade(values: Values) -> CalcResult:
    """Rowing visor brim shade proportion."""
    brim = values.positive("visor_brim_cm")
    face = values.positive("face_width_cm")
    return "visor_shades" if brim >= face / 2 else "visor_narrow", {
        "brim_ratio": v.quantize(brim / face, "0.001")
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


@C("shorts_inseam_cm thigh_cm")
def rowing_shorts_inseam(values: Values) -> CalcResult:
    """Rowing shorts inseam proportion of thigh."""
    inseam = values.positive("shorts_inseam_cm")
    thigh = values.positive("thigh_cm")
    return "inseam_long" if inseam >= thigh * Decimal("0.7") else "inseam_short", {
        "inseam_share_pct": pct(inseam, thigh)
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


@C("trisuit_pocket_count:i gels:i")
def triathlon_gel_pockets(values: Values) -> CalcResult:
    """Trisuit gel pocket provision against gels carried."""
    pockets = values.positive_int("trisuit_pocket_count")
    gels = values.positive_int("gels")
    return "gels_carried" if pockets >= gels else "gels_short", {"margin": pockets - gels}


@C("transition_seconds:i allowed_seconds:i")
def triathlon_transition_time(values: Values) -> CalcResult:
    """Transition time against the target allowance."""
    seconds = values.positive_int("transition_seconds")
    allowed = values.positive_int("allowed_seconds")
    return "transition_fast" if seconds <= allowed else "transition_slow", {
        "margin_seconds": allowed - seconds
    }


@C("race_belt_length_cm waist_cm")
def triathlon_race_belt(values: Values) -> CalcResult:
    """Race belt length ease over waist."""
    belt = values.positive("race_belt_length_cm")
    waist = values.positive("waist_cm")
    return "belt_fits" if belt >= waist else "belt_tight", {
        "ease_cm": v.quantize(belt - waist, "0.1")
    }


@C("shoe_elastic_laces:i transition_saving_seconds:i")
def triathlon_elastic_laces(values: Values) -> CalcResult:
    """Elastic lace provision and transition saving."""
    laces = values.nonnegative_int("shoe_elastic_laces")
    saving = values.nonnegative_int("transition_saving_seconds")
    return "laces_fitted" if laces >= 2 else "laces_standard", {"saving_seconds": saving}


@C("swim_cap_circumference_cm head_circumference_cm")
def triathlon_swim_cap(values: Values) -> CalcResult:
    """Swim cap circumference grip over the head."""
    cap = values.positive("swim_cap_circumference_cm")
    head = values.positive("head_circumference_cm")
    return "cap_grips" if cap <= head else "cap_slips", {"margin_cm": v.quantize(head - cap, "0.1")}


@C("aero_helmet_tail_cm head_length_cm")
def triathlon_aero_helmet(values: Values) -> CalcResult:
    """Aero helmet tail length against head length."""
    tail = values.positive("aero_helmet_tail_cm")
    head = values.positive("head_length_cm")
    return "helmet_aero" if tail >= head else "helmet_standard", {
        "tail_ratio": v.quantize(tail / head, "0.001")
    }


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


@C("shorts_split_cm thigh_cm")
def running_shorts_split(values: Values) -> CalcResult:
    """Shorts side split length proportion of thigh."""
    split = values.decimal("shorts_split_cm")
    thigh = values.positive("thigh_cm")
    return "split_ample" if split >= 8 else "split_limited", {"split_share_pct": pct(split, thigh)}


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


@C("cap_brim_cm face_width_cm")
def running_cap_brim(values: Values) -> CalcResult:
    """Running cap brim shade proportion."""
    brim = values.positive("cap_brim_cm")
    face = values.positive("face_width_cm")
    return "brim_shades" if brim >= face / 2 else "brim_narrow", {
        "brim_ratio": v.quantize(brim / face, "0.001")
    }


@C("arm_sleeve_compression_bp:bp required_bp:bp")
def running_arm_sleeve(values: Values) -> CalcResult:
    """Arm sleeve compression against requirement."""
    compression = values.integer("arm_sleeve_compression_bp")
    required = values.integer("required_bp")
    return "compression_held" if compression >= required else "compression_light", {
        "margin_bp": compression - required
    }


@C("belt_pocket_count:i gels:i")
def running_gel_belt(values: Values) -> CalcResult:
    """Gel belt pocket provision against gels carried."""
    pockets = values.positive_int("belt_pocket_count")
    gels = values.positive_int("gels")
    return "gels_carried" if pockets >= gels else "gels_short", {"margin": pockets - gels}


@C("reflective_area_cm2 required_cm2")
def running_reflective_area(values: Values) -> CalcResult:
    """Reflective area against night visibility requirement."""
    area = values.decimal("reflective_area_cm2")
    required = values.positive("required_cm2")
    return "visible_held" if area >= required else "visible_low", {
        "margin_cm2": v.quantize(area - required, "0.1")
    }


@C("shoe_grip required_grip")
def badminton_shoe_grip(values: Values) -> CalcResult:
    """Court shoe grip coefficient against requirement."""
    grip = values.decimal("shoe_grip")
    required = values.positive("required_grip")
    return "grip_held" if grip >= required else "grip_slips", {
        "margin": v.quantize(grip - required, "0.001")
    }


@C("shirt_weight_g body_weight_kg")
def badminton_shirt_weight(values: Values) -> CalcResult:
    """Badminton shirt weight in grams per kilogram of body weight."""
    shirt = values.positive("shirt_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = shirt / body
    return "shirt_light" if per_kg <= 2 else "shirt_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


@C("shorts_length_cm thigh_cm")
def badminton_shorts_length(values: Values) -> CalcResult:
    """Badminton shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh * Decimal("0.8") else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("wristband_absorbency_ml sweat_ml")
def badminton_wristband(values: Values) -> CalcResult:
    """Wristband absorbency against match sweat volume."""
    absorbency = values.positive("wristband_absorbency_ml")
    sweat = values.positive("sweat_ml")
    return "wristband_holds" if absorbency >= sweat else "wristband_saturated", {
        "margin_ml": v.quantize(absorbency - sweat, "0.1")
    }


@C("sock_cushion_mm court_hours")
def badminton_sock_cushion(values: Values) -> CalcResult:
    """Sock cushioning thickness against court hours."""
    cushion = values.positive("sock_cushion_mm")
    hours = values.positive("court_hours")
    return "cushion_held" if cushion >= 3 or hours <= 2 else "cushion_thin", {
        "mm_per_hour": v.quantize(cushion / hours, "0.01")
    }


@C("skirt_length_cm thigh_cm")
def badminton_skirt_length(values: Values) -> CalcResult:
    """Badminton skirt length proportion of thigh."""
    skirt = values.positive("skirt_length_cm")
    thigh = values.positive("thigh_cm")
    return "skirt_classic" if skirt >= thigh * Decimal("0.8") else "skirt_short", {
        "skirt_share_pct": pct(skirt, thigh)
    }


@C("headband_absorbency_ml sweat_ml")
def badminton_headband(values: Values) -> CalcResult:
    """Headband absorbency against match sweat volume."""
    absorbency = values.positive("headband_absorbency_ml")
    sweat = values.positive("sweat_ml")
    return "headband_holds" if absorbency >= sweat else "headband_saturated", {
        "margin_ml": v.quantize(absorbency - sweat, "0.1")
    }


@C("kit_weight_g body_weight_kg")
def badminton_kit_weight(values: Values) -> CalcResult:
    """Badminton kit weight in grams per kilogram of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = kit / body
    return "kit_light" if per_kg <= 6 else "kit_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


CYCLING_ERGONOMICS_CALCS: tuple[Calc, ...] = C.calcs
