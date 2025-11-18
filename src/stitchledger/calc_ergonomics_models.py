"""Ergonomics arithmetic: workstation fit behind sewing output.

Operators produce at the pace their workstation allows. These
calculators state repetition load, reach envelope, lighting
adequacy, rest-break ratios and seated posture load so line
design carries numbers beside SMV.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("quality")


C.models(
    "athleisure-phone-pocket|pocket_depth_cm phone_length_cm|"
    "a:positive:pocket_depth_cm,b:positive:phone_length_cm|-|phone_fits phone_protrudes a>=b|"
    "margin_cm=v.quantize(a - b, '0.1')|Side pocket depth against phone length.",
    "athleisure-hem-grip|hem_grip_cn required_cn|"
    "a:positive:hem_grip_cn,b:positive:required_cn|-|hem_stays hem_rides a>=b|"
    "margin_cn=v.quantize(a - b, '0.1')|"
    "Silicone hem grip force against the stay-put requirement.",
    "athleisure-compression-level|compression_bp:bp required_bp:bp|"
    "a:integer+dec:compression_bp,b:integer+dec:required_bp|-|"
    "compression_held compression_light a>=b|margin_bp=a - b|"
    "Compression share against the support requirement.",
    "compression-pressure-margin|pressure_mmhg required_mmhg|"
    "a:decimal:pressure_mmhg,b:positive:required_mmhg|-|pressure_held pressure_low a>=b|"
    "margin_mmhg=v.quantize(a - b, '0.1')|"
    "Measured interface pressure against the prescribed grade.",
    "thermal-layering-need|thermal_resistance clo_required|"
    "a:decimal:thermal_resistance,b:positive:clo_required|-|"
    "thermal_covered thermal_short a>=b|clo_margin=v.quantize(a - b, '0.01')|"
    "Insulation provided against the activity-and-weather requirement.",
    "athleisure-waistband-height|waistband_height_cm waist_cm|"
    "a:positive:waistband_height_cm,b:positive:waist_cm|-|rise_high rise_mid a>=10|"
    "band_share_pct=pct(a, b)|High-rise waistband height proportion of waist.",
    "athleisure-seam-placement|seam_offset_cm chafe_zone_cm|"
    "a:decimal:seam_offset_cm,b:positive:chafe_zone_cm|-|seam_clear seam_in_zone a>=b|"
    "margin_cm=v.quantize(a - b, '0.1')|Seam offset from the chafe zone centre.",
    "athleisure-size-inclusivity|size_range_count:i base_sizes:i|"
    "a:positive_int+dec:size_range_count,b:positive_int+dec:base_sizes|-|"
    "range_inclusive range_standard a>=b+4|extra_sizes=a - b|"
    "Size range count against the base range for inclusivity.",
    "repetition-load-per-shift|repetitions_per_minute:i shift_minutes:i|"
    "rate:positive_int:repetitions_per_minute,shift_minutes:positive_int:shift_minutes|"
    "total=rate * shift_minutes|repetition_high repetition_held total > 10000|"
    "repetitions_per_shift=total;repetitions_per_hour=rate * 60;shift_minutes=shift_minutes|"
    "Repetitions per shift at a stated per-minute rate.~Rate times shift minutes states total "
    "repetition exposure, against ten thousand, job rotation stops being a poster and becomes "
    "a schedule requirement.",
    "reach-envelope-share|reach_cm comfortable_reach_cm|reach:positive:reach_cm,"
    "comfortable:positive:comfortable_reach_cm|share=reach / comfortable|reach_stretched "
    "reach_held share > 1|reach_share_pct=v.quantize(share * 100);"
    "excess_cm=v.quantize(max(reach - comfortable, Decimal(0)));"
    "comfortable_reach_cm=v.quantize(comfortable)|Work reach as share of comfortable reach "
    "envelope.~Required over comfortable reach states stretch load, beyond the envelope, every "
    "cycle borrows from shoulders, which the verdict names before injury reports do.",
    "lighting-adequacy-ratio|lux_level target_lux|lux:positive:lux_level,"
    "target:positive:target_lux|share=lux / target|lighting_dim lighting_held share < "
    "Decimal('0.8')|adequacy_pct=v.quantize(share * 100);shortfall_lux=v.quantize(max(target - "
    "lux, Decimal(0)));lux_level=v.quantize(lux)|Workstation lighting against a stated lux "
    "target.~Measured over target lux states visual-task adequacy, inspection under dim light "
    "manufactures escapes, so the ratio belongs beside defect data.",
    "manual-handling-load|load_kg lifts_per_hour:i|load_kg:positive:load_kg,"
    "lifts:positive_int:lifts_per_hour|hourly_kg=load_kg * lifts|handling_heavy handling_held "
    "hourly_kg > 1000|kg_per_hour=v.quantize(hourly_kg);tonnes_per_shift=v.quantize(hourly_kg "
    "* 8 / 1000);lifts_per_hour=lifts|Manual handling load per hour from lift weight and "
    "rate.~Kilograms times lifts per hour states cumulative load, against a tonne an hour, "
    "trolleys and lift tables stop being capital requests and become arithmetic.",
    "noise-dose-share|noise_db exposure_hours|noise_db:positive:noise_db,"
    "exposure_hours:positive:exposure_hours|allowed_hours=Decimal(8) / Decimal(2) ** "
    "((noise_db - 85) / 3);dose_share=exposure_hours / allowed_hours|noise_over noise_held "
    "dose_share > 1|dose_pct=v.quantize(dose_share * 100);"
    "allowed_hours=v.quantize(allowed_hours);exposure_hours=v.quantize(exposure_hours)|Noise "
    "dose share from level and exposure hours, 85 dB base.~Each 3 dB above 85 halves allowed "
    "time, dose share states hearing-conservation need beside the meter reading, not after "
    "audiometry finds the damage.",
    "heat-stress-index|temperature_c humidity_bp:bp|temperature:positive:temperature_c,"
    "humidity_share:bp_frac:humidity_bp|index=temperature + humidity_share * 5|heat_high "
    "heat_held index > 35|heat_index_c=v.quantize(index);temperature_c=v.quantize(temperature);"
    "humidity_pct=v.quantize(humidity_share * 100)|Heat stress index from temperature and "
    "humidity share.~Temperature adjusted by humidity states effective heat load, above thirty,"
    " work-rest cycles and water provision are production planning, not welfare extras.",
    "bench-height-fit|bench_height_cm elbow_height_cm|bench:positive:bench_height_cm,"
    "elbow:positive:elbow_height_cm|offset=bench - elbow|bench_misfit bench_fitted abs(offset) "
    "> 5|offset_cm=v.quantize(offset);bench_height_cm=v.quantize(bench);"
    "elbow_height_cm=v.quantize(elbow)|Bench height fit against operator elbow height.~Bench "
    "minus elbow height states posture offset, beyond five centimetres either way, shoulder or "
    "back load is built into every cycle at that station.",
    "pedal-cycle-load|pedal_cycles_per_minute:i shift_minutes:i|"
    "rate:positive_int:pedal_cycles_per_minute,shift_minutes:positive_int:shift_minutes|"
    "total=rate * shift_minutes|pedal_heavy pedal_held total > 8000|cycles_per_shift=total;"
    "cycles_per_hour=rate * 60;shift_minutes=shift_minutes|Pedal cycles per shift at a stated "
    "per-minute rate.~Rate times shift minutes states lower-limb repetition, beside hand "
    "repetition it completes the workstation load picture SMV alone never shows.",
    "visual-distance-fit|eye_distance_cm target_distance_cm|distance:positive:eye_distance_cm,"
    "target:positive:target_distance_cm|share=distance / target|distance_close distance_held "
    "share < Decimal('0.8')|distance_share_pct=v.quantize(share * 100);"
    "eye_distance_cm=v.quantize(distance);target_distance_cm=v.quantize(target)|Viewing "
    "distance fit against a stated target distance.~Actual over target distance states "
    "eye-strain load for inspection tasks, too close for too long is a defect escape cause "
    "with a simple physical fix.",
    "job-rotation-coverage|rotation_stations:i operators:i shift_minutes:i|"
    "station_count:positive_int:rotation_stations,operator_count:positive_int:operators,"
    "shift_minutes:positive_int:shift_minutes|minutes_each=Decimal(shift_minutes) / "
    "station_count|rotation_thin rotation_held operator_count < station_count|"
    "minutes_per_station=v.quantize(minutes_each);stations=station_count;"
    "operators=operator_count|Job rotation minutes per station for an operator group.~Shift "
    "minutes over rotation stations states exposure per task before rotation, operators beside "
    "it shows whether rotation is staffed or merely scheduled.",
    "compression-garment-grade|limb_circumference_cm garment_circumference_cm|"
    "limb:positive:limb_circumference_cm,garment:positive:garment_circumference_cm|"
    "reduction=pct(limb - garment, limb)|compression_firm compression_light reduction >= 20|"
    "reduction_pct=reduction;negative_ease_cm=v.quantize(limb - garment, '0.1')|Compression "
    "from garment circumference below the limb measurement..",
    "sweat-management-capacity|sweat_rate_ml_hour duration_hours absorbency_ml|"
    "rate:positive:sweat_rate_ml_hour,duration:positive:duration_hours,"
    "absorbency:positive:absorbency_ml|produced=rate * duration|sweat_managed sweat_saturated "
    "absorbency >= produced|produced_ml=v.quantize(produced, '0.1');"
    "headroom_ml=v.quantize(absorbency - produced, '0.1')|Sweat produced over the session "
    "against fabric absorbency..",
    "running-gait-pace|stride_length_m cadence_spm:i|stride:positive:stride_length_m,"
    "cadence:positive_int:cadence_spm|speed=stride * cadence * 60 / 1000|pace_fast pace_steady "
    "speed >= 15|speed_kmh=v.quantize(speed, '0.01');pace_min_per_km=v.quantize(Decimal(60) / "
    "speed, '0.01')|Running speed from stride length and cadence..",
    "joint-flexion-strain|joint_angle_degrees fabric_strain_bp:bp limit_bp:bp|"
    "angle:decimal:joint_angle_degrees,strain:integer:fabric_strain_bp,limit:integer:limit_bp|"
    "-|flexion_free flexion_restricted strain <= limit|joint_angle_degrees=v.quantize(angle, "
    "'0.1');strain_margin_bp=limit - strain|Fabric strain at joint flexion against the comfort "
    "limit..",
    "chafe-resistance-cycles|chafe_cycles:i required_cycles:i friction_coefficient|"
    "cycles:positive_int:chafe_cycles,required:positive_int:required_cycles,"
    "friction:decimal:friction_coefficient|-|chafe_held chafe_risk cycles >= required|"
    "cycle_margin=cycles - required;friction_coefficient=v.quantize(friction, '0.001')|"
    "Skin-contact abrasion cycles against requirement at the friction level..",
    "night-visibility-strip|reflective_strip_m visibility_required_m strip_width_cm|"
    "strip:decimal:reflective_strip_m,required:positive:visibility_required_m,"
    "width:positive:strip_width_cm|-|visible_held visible_short strip >= required|"
    "margin_m=v.quantize(strip - required, '0.01');reflective_area_cm2=v.quantize(strip * 100 "
    "* width, '0.1')|Reflective strip length against the night-visibility requirement..",
    "athleisure-squat-strain|squat_depth_cm fabric_strain_bp:bp limit_bp:bp|"
    "depth:positive:squat_depth_cm,strain:integer:fabric_strain_bp,limit:integer:limit_bp|-|"
    "squat_opaque squat_sheer strain <= limit|squat_depth_cm=v.quantize(depth, '0.1');"
    "strain_margin_bp=limit - strain|Legging fabric strain at squat depth against opacity "
    "limit..",
    "athleisure-mesh-ventilation|mesh_share_bp:bp ventilation_required_bp:bp|"
    "mesh:integer:mesh_share_bp,required:integer:ventilation_required_bp|-|ventilation_held "
    "ventilation_low mesh >= required|margin_bp=mesh - required;"
    "mesh_pct=v.quantize(Decimal(mesh) / 100, '0.01')|Mesh panel share against the ventilation "
    "requirement..",
    "rest-break-ratio|break_minutes:i shift_minutes:i|break_minutes:positive_int:break_minutes,"
    "shift_minutes:positive_int:shift_minutes|!2:out_of_range:break_minutes cannot exceed "
    "shift_minutes:break_minutes:break_minutes > shift_minutes;share=Decimal(break_minutes) / "
    "shift_minutes|breaks_thin breaks_held share < Decimal('0.1')|"
    "break_share_pct=v.quantize(share * 100);work_minutes=shift_minutes - break_minutes;"
    "break_minutes=break_minutes|Rest-break share of shift minutes against a floor.~Break over "
    "shift minutes states recovery provision, below a tenth, fatigue curves in hourly output "
    "have a cause that supervision cannot shout away.",
    "seated-posture-share|seated_hours shift_hours|seated:positive:seated_hours,"
    "shift:positive:shift_hours|!2:out_of_range:seated_hours cannot exceed "
    "shift_hours:seated_hours:seated > shift;share=seated / shift|seated_long seated_held "
    "share > Decimal('0.85')|seated_share_pct=v.quantize(share * 100);"
    "standing_hours=v.quantize(shift - seated);seated_hours=v.quantize(seated)|Seated share of "
    "shift hours for posture rotation planning.~Seated over shift hours states static-posture "
    "load, near a full shift seated, standing rotation or sit-stand benches are the "
    "intervention, not exhortation.",
)

ERGONOMICS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
