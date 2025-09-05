"""Ergonomics arithmetic: workstation fit behind sewing output.

Operators produce at the pace their workstation allows. These
calculators state repetition load, reach envelope, lighting
adequacy, rest-break ratios and seated posture load so line
design carries numbers beside SMV.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct
from stitchledger.errors import out_of_range

C = grouped("quality")


@C("repetitions_per_minute:i shift_minutes:i")
def repetition_load_per_shift(values: Values) -> CalcResult:
    """Repetitions per shift at a stated per-minute rate.

    Rate times shift minutes states total repetition exposure;
    against ten thousand, job rotation stops being a poster
    and becomes a schedule requirement.
    """
    rate = values.positive_int("repetitions_per_minute")
    shift_minutes = values.positive_int("shift_minutes")
    total = rate * shift_minutes
    return "repetition_high" if total > 10000 else "repetition_held", {
        "repetitions_per_shift": total,
        "repetitions_per_hour": rate * 60,
        "shift_minutes": shift_minutes,
    }


@C("reach_cm comfortable_reach_cm")
def reach_envelope_share(values: Values) -> CalcResult:
    """Work reach as share of comfortable reach envelope.

    Required over comfortable reach states stretch load;
    beyond the envelope, every cycle borrows from shoulders,
    which the verdict names before injury reports do.
    """
    reach = values.positive("reach_cm")
    comfortable = values.positive("comfortable_reach_cm")
    share = reach / comfortable
    return "reach_stretched" if share > 1 else "reach_held", {
        "reach_share_pct": v.quantize(share * 100),
        "excess_cm": v.quantize(max(reach - comfortable, Decimal(0))),
        "comfortable_reach_cm": v.quantize(comfortable),
    }


@C("lux_level target_lux")
def lighting_adequacy_ratio(values: Values) -> CalcResult:
    """Workstation lighting against a stated lux target.

    Measured over target lux states visual-task adequacy;
    inspection under dim light manufactures escapes, so the
    ratio belongs beside defect data.
    """
    lux = values.positive("lux_level")
    target = values.positive("target_lux")
    share = lux / target
    return "lighting_dim" if share < Decimal("0.8") else "lighting_held", {
        "adequacy_pct": v.quantize(share * 100),
        "shortfall_lux": v.quantize(max(target - lux, Decimal(0))),
        "lux_level": v.quantize(lux),
    }


@C("break_minutes:i shift_minutes:i")
def rest_break_ratio(values: Values) -> CalcResult:
    """Rest-break share of shift minutes against a floor.

    Break over shift minutes states recovery provision; below
    a tenth, fatigue curves in hourly output have a cause
    that supervision cannot shout away.
    """
    break_minutes = values.positive_int("break_minutes")
    shift_minutes = values.positive_int("shift_minutes")
    if break_minutes > shift_minutes:
        raise out_of_range("break_minutes cannot exceed shift_minutes", field="break_minutes")
    share = Decimal(break_minutes) / shift_minutes
    return "breaks_thin" if share < Decimal("0.1") else "breaks_held", {
        "break_share_pct": v.quantize(share * 100),
        "work_minutes": shift_minutes - break_minutes,
        "break_minutes": break_minutes,
    }


@C("seated_hours shift_hours")
def seated_posture_share(values: Values) -> CalcResult:
    """Seated share of shift hours for posture rotation planning.

    Seated over shift hours states static-posture load; near
    a full shift seated, standing rotation or sit-stand
    benches are the intervention, not exhortation.
    """
    seated = values.positive("seated_hours")
    shift = values.positive("shift_hours")
    if seated > shift:
        raise out_of_range("seated_hours cannot exceed shift_hours", field="seated_hours")
    share = seated / shift
    return "seated_long" if share > Decimal("0.85") else "seated_held", {
        "seated_share_pct": v.quantize(share * 100),
        "standing_hours": v.quantize(shift - seated),
        "seated_hours": v.quantize(seated),
    }


@C("load_kg lifts_per_hour:i")
def manual_handling_load(values: Values) -> CalcResult:
    """Manual handling load per hour from lift weight and rate.

    Kilograms times lifts per hour states cumulative load;
    against a tonne an hour, trolleys and lift tables stop
    being capital requests and become arithmetic.
    """
    load_kg = values.positive("load_kg")
    lifts = values.positive_int("lifts_per_hour")
    hourly_kg = load_kg * lifts
    return "handling_heavy" if hourly_kg > 1000 else "handling_held", {
        "kg_per_hour": v.quantize(hourly_kg),
        "tonnes_per_shift": v.quantize(hourly_kg * 8 / 1000),
        "lifts_per_hour": lifts,
    }


@C("noise_db exposure_hours")
def noise_dose_share(values: Values) -> CalcResult:
    """Noise dose share from level and exposure hours, 85 dB base.

    Each 3 dB above 85 halves allowed time; dose share states
    hearing-conservation need beside the meter reading, not
    after audiometry finds the damage.
    """
    noise_db = values.positive("noise_db")
    exposure_hours = values.positive("exposure_hours")
    allowed_hours = Decimal(8) / (Decimal(2) ** ((noise_db - 85) / 3))
    dose_share = exposure_hours / allowed_hours
    return "noise_over" if dose_share > 1 else "noise_held", {
        "dose_pct": v.quantize(dose_share * 100),
        "allowed_hours": v.quantize(allowed_hours),
        "exposure_hours": v.quantize(exposure_hours),
    }


@C("temperature_c humidity_bp:bp")
def heat_stress_index(values: Values) -> CalcResult:
    """Heat stress index from temperature and humidity share.

    Temperature adjusted by humidity states effective heat
    load; above thirty, work-rest cycles and water provision
    are production planning, not welfare extras.
    """
    temperature = values.positive("temperature_c")
    humidity_share = values.bp_frac("humidity_bp")
    index = temperature + humidity_share * 5
    return "heat_high" if index > 35 else "heat_held", {
        "heat_index_c": v.quantize(index),
        "temperature_c": v.quantize(temperature),
        "humidity_pct": v.quantize(humidity_share * 100),
    }


@C("bench_height_cm elbow_height_cm")
def bench_height_fit(values: Values) -> CalcResult:
    """Bench height fit against operator elbow height.

    Bench minus elbow height states posture offset; beyond
    five centimetres either way, shoulder or back load is
    built into every cycle at that station.
    """
    bench = values.positive("bench_height_cm")
    elbow = values.positive("elbow_height_cm")
    offset = bench - elbow
    return "bench_misfit" if abs(offset) > 5 else "bench_fitted", {
        "offset_cm": v.quantize(offset),
        "bench_height_cm": v.quantize(bench),
        "elbow_height_cm": v.quantize(elbow),
    }


@C("pedal_cycles_per_minute:i shift_minutes:i")
def pedal_cycle_load(values: Values) -> CalcResult:
    """Pedal cycles per shift at a stated per-minute rate.

    Rate times shift minutes states lower-limb repetition;
    beside hand repetition it completes the workstation load
    picture SMV alone never shows.
    """
    rate = values.positive_int("pedal_cycles_per_minute")
    shift_minutes = values.positive_int("shift_minutes")
    total = rate * shift_minutes
    return "pedal_heavy" if total > 8000 else "pedal_held", {
        "cycles_per_shift": total,
        "cycles_per_hour": rate * 60,
        "shift_minutes": shift_minutes,
    }


@C("eye_distance_cm target_distance_cm")
def visual_distance_fit(values: Values) -> CalcResult:
    """Viewing distance fit against a stated target distance.

    Actual over target distance states eye-strain load for
    inspection tasks; too close for too long is a defect
    escape cause with a simple physical fix.
    """
    distance = values.positive("eye_distance_cm")
    target = values.positive("target_distance_cm")
    share = distance / target
    return "distance_close" if share < Decimal("0.8") else "distance_held", {
        "distance_share_pct": v.quantize(share * 100),
        "eye_distance_cm": v.quantize(distance),
        "target_distance_cm": v.quantize(target),
    }


@C("rotation_stations:i operators:i shift_minutes:i")
def job_rotation_coverage(values: Values) -> CalcResult:
    """Job rotation minutes per station for an operator group.

    Shift minutes over rotation stations states exposure per
    task before rotation; operators beside it shows whether
    rotation is staffed or merely scheduled.
    """
    station_count = values.positive_int("rotation_stations")
    operator_count = values.positive_int("operators")
    shift_minutes = values.positive_int("shift_minutes")
    minutes_each = Decimal(shift_minutes) / station_count
    return "rotation_thin" if operator_count < station_count else "rotation_held", {
        "minutes_per_station": v.quantize(minutes_each),
        "stations": station_count,
        "operators": operator_count,
    }


@C("limb_circumference_cm garment_circumference_cm")
def compression_garment_grade(values: Values) -> CalcResult:
    """Compression from garment circumference below the limb measurement."""
    limb = values.positive("limb_circumference_cm")
    garment = values.positive("garment_circumference_cm")
    reduction = pct(limb - garment, limb)
    return "compression_firm" if reduction >= 20 else "compression_light", {
        "reduction_pct": reduction,
        "negative_ease_cm": v.quantize(limb - garment, "0.1"),
    }


@C("pressure_mmhg required_mmhg")
def compression_pressure_margin(values: Values) -> CalcResult:
    """Measured interface pressure against the prescribed grade."""
    pressure = values.decimal("pressure_mmhg")
    required = values.positive("required_mmhg")
    return "pressure_held" if pressure >= required else "pressure_low", {
        "margin_mmhg": v.quantize(pressure - required, "0.1")
    }


@C("sweat_rate_ml_hour duration_hours absorbency_ml")
def sweat_management_capacity(values: Values) -> CalcResult:
    """Sweat produced over the session against fabric absorbency."""
    rate = values.positive("sweat_rate_ml_hour")
    duration = values.positive("duration_hours")
    absorbency = values.positive("absorbency_ml")
    produced = rate * duration
    return "sweat_managed" if absorbency >= produced else "sweat_saturated", {
        "produced_ml": v.quantize(produced, "0.1"),
        "headroom_ml": v.quantize(absorbency - produced, "0.1"),
    }


@C("stride_length_m cadence_spm:i")
def running_gait_pace(values: Values) -> CalcResult:
    """Running speed from stride length and cadence."""
    stride = values.positive("stride_length_m")
    cadence = values.positive_int("cadence_spm")
    speed = stride * cadence * 60 / 1000
    return "pace_fast" if speed >= 15 else "pace_steady", {
        "speed_kmh": v.quantize(speed, "0.01"),
        "pace_min_per_km": v.quantize(Decimal(60) / speed, "0.01"),
    }


@C("joint_angle_degrees fabric_strain_bp:bp limit_bp:bp")
def joint_flexion_strain(values: Values) -> CalcResult:
    """Fabric strain at joint flexion against the comfort limit."""
    angle = values.decimal("joint_angle_degrees")
    strain = values.integer("fabric_strain_bp")
    limit = values.integer("limit_bp")
    return "flexion_free" if strain <= limit else "flexion_restricted", {
        "joint_angle_degrees": v.quantize(angle, "0.1"),
        "strain_margin_bp": limit - strain,
    }


@C("thermal_resistance clo_required")
def thermal_layering_need(values: Values) -> CalcResult:
    """Insulation provided against the activity-and-weather requirement."""
    provided = values.decimal("thermal_resistance")
    required = values.positive("clo_required")
    return "thermal_covered" if provided >= required else "thermal_short", {
        "clo_margin": v.quantize(provided - required, "0.01")
    }


@C("chafe_cycles:i required_cycles:i friction_coefficient")
def chafe_resistance_cycles(values: Values) -> CalcResult:
    """Skin-contact abrasion cycles against requirement at the friction level."""
    cycles = values.positive_int("chafe_cycles")
    required = values.positive_int("required_cycles")
    friction = values.decimal("friction_coefficient")
    return "chafe_held" if cycles >= required else "chafe_risk", {
        "cycle_margin": cycles - required,
        "friction_coefficient": v.quantize(friction, "0.001"),
    }


@C("reflective_strip_m visibility_required_m strip_width_cm")
def night_visibility_strip(values: Values) -> CalcResult:
    """Reflective strip length against the night-visibility requirement."""
    strip = values.decimal("reflective_strip_m")
    required = values.positive("visibility_required_m")
    width = values.positive("strip_width_cm")
    return "visible_held" if strip >= required else "visible_short", {
        "margin_m": v.quantize(strip - required, "0.01"),
        "reflective_area_cm2": v.quantize(strip * 100 * width, "0.1"),
    }


@C("squat_depth_cm fabric_strain_bp:bp limit_bp:bp")
def athleisure_squat_strain(values: Values) -> CalcResult:
    """Legging fabric strain at squat depth against opacity limit."""
    depth = values.positive("squat_depth_cm")
    strain = values.integer("fabric_strain_bp")
    limit = values.integer("limit_bp")
    return "squat_opaque" if strain <= limit else "squat_sheer", {
        "squat_depth_cm": v.quantize(depth, "0.1"),
        "strain_margin_bp": limit - strain,
    }


@C("waistband_height_cm waist_cm")
def athleisure_waistband_height(values: Values) -> CalcResult:
    """High-rise waistband height proportion of waist."""
    band = values.positive("waistband_height_cm")
    waist = values.positive("waist_cm")
    return "rise_high" if band >= 10 else "rise_mid", {"band_share_pct": pct(band, waist)}


@C("pocket_depth_cm phone_length_cm")
def athleisure_phone_pocket(values: Values) -> CalcResult:
    """Side pocket depth against phone length."""
    pocket = values.positive("pocket_depth_cm")
    phone = values.positive("phone_length_cm")
    return "phone_fits" if pocket >= phone else "phone_protrudes", {
        "margin_cm": v.quantize(pocket - phone, "0.1")
    }


@C("compression_bp:bp required_bp:bp")
def athleisure_compression_level(values: Values) -> CalcResult:
    """Compression share against the support requirement."""
    compression = values.integer("compression_bp")
    required = values.integer("required_bp")
    return "compression_held" if compression >= required else "compression_light", {
        "margin_bp": compression - required
    }


@C("seam_offset_cm chafe_zone_cm")
def athleisure_seam_placement(values: Values) -> CalcResult:
    """Seam offset from the chafe zone centre."""
    offset = values.decimal("seam_offset_cm")
    zone = values.positive("chafe_zone_cm")
    return "seam_clear" if offset >= zone else "seam_in_zone", {
        "margin_cm": v.quantize(offset - zone, "0.1")
    }


@C("mesh_share_bp:bp ventilation_required_bp:bp")
def athleisure_mesh_ventilation(values: Values) -> CalcResult:
    """Mesh panel share against the ventilation requirement."""
    mesh = values.integer("mesh_share_bp")
    required = values.integer("ventilation_required_bp")
    return "ventilation_held" if mesh >= required else "ventilation_low", {
        "margin_bp": mesh - required,
        "mesh_pct": v.quantize(Decimal(mesh) / 100, "0.01"),
    }


@C("hem_grip_cn required_cn")
def athleisure_hem_grip(values: Values) -> CalcResult:
    """Silicone hem grip force against the stay-put requirement."""
    grip = values.positive("hem_grip_cn")
    required = values.positive("required_cn")
    return "hem_stays" if grip >= required else "hem_rides", {
        "margin_cn": v.quantize(grip - required, "0.1")
    }


@C("size_range_count:i base_sizes:i")
def athleisure_size_inclusivity(values: Values) -> CalcResult:
    """Size range count against the base range for inclusivity."""
    count = values.positive_int("size_range_count")
    base = values.positive_int("base_sizes")
    return "range_inclusive" if count >= base + 4 else "range_standard", {
        "extra_sizes": count - base
    }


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


ERGONOMICS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
