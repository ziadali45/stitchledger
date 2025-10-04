"""Flatbed knitwear arithmetic: gauge, loop, density and linking.

Knitted panels are counted in courses and wales before they
are weighed; each calculator states its counting model.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("production")


C.models(
    "knit-gauge-needles|gauge_per_inch bed_width_inch|gauge:positive:gauge_per_inch,"
    "width:positive:bed_width_inch|needles=gauge * width|knit_fine_gauge knit_coarse_gauge "
    "gauge >= 12|needle_count=v.quantize(needles, '1');pitch_mm=v.quantize(Decimal('25.4') / "
    "gauge, '0.001')|Working needles across a flatbed machine bed width..",
    "knit-loop-length|yarn_m courses:i wales:i|yarn:positive:yarn_m,"
    "courses:positive_int:courses,wales:positive_int:wales|loops=courses * wales;loop_mm=yarn "
    "* 1000 / loops|loop_long loop_tight loop_mm > 6|loop_length_mm=v.quantize(loop_mm, "
    "'0.001');total_loops=loops|Loop length from yarn consumed over stated courses and wales..",
    "knit-course-density|courses:i length_cm|courses:positive_int:courses,"
    "length:positive:length_cm|per_cm=courses / length;row_mm=length * 10 / courses|"
    "knit_dense_rows knit_open_rows per_cm > 8|courses_per_cm=v.quantize(per_cm);"
    "row_height_mm=v.quantize(row_mm, '0.001')|Courses per centimetre and row height from "
    "knitted length..",
    "knit-wale-density|wales:i width_cm|wales:positive_int:wales,width:positive:width_cm|"
    "per_cm=wales / width;spacing=width * 10 / wales|knit_dense_wales knit_open_wales per_cm > "
    "7|wales_per_cm=v.quantize(per_cm);wale_spacing_mm=v.quantize(spacing, '0.001')|Wales per "
    "centimetre and wale spacing from panel width..",
    "knit-panel-set-weight|panel_area_m2 fabric_gsm panels:i|area:positive:panel_area_m2,"
    "gsm:positive:fabric_gsm,panels:positive_int:panels|each_g=area * gsm;total_g=each_g * "
    "panels|knit_heavy_panel knit_light_panel each_g > 250|panel_weight_g=v.quantize(each_g, "
    "'0.1');set_weight_g=v.quantize(total_g, '0.1')|Panel weight across a garment set at "
    "stated fabric weight..",
    "knit-yarn-order|garments:i yarn_g_per_garment waste_bp:bp|garments:positive_int:garments,"
    "per_garment:positive:yarn_g_per_garment,waste:bp_frac:waste_bp|net_kg=garments * "
    "per_garment / 1000;gross_kg=net_kg * (1 + waste)|yarn_order_large yarn_order_standard "
    "gross_kg > 500|net_yarn_kg=v.quantize(net_kg);gross_yarn_kg=v.quantize(gross_kg)|Yarn to "
    "order including knitting waste allowance..",
    "knit-machine-hours|courses:i courses_per_minute garments:i|courses:positive_int:courses,"
    "speed:positive:courses_per_minute,garments:positive_int:garments|minutes_each=courses / "
    "speed;hours=minutes_each * garments / 60|knit_capacity_tight knit_capacity_open hours > "
    "160|minutes_per_garment=v.quantize(minutes_each, '0.1');machine_hours=v.quantize(hours)|"
    "Machine hours for a garment batch at carriage speed..",
    "knit-rib-recovery-share|stretched_cm recovered_cm original_cm|"
    "stretched:positive:stretched_cm,recovered:positive:recovered_cm,"
    "original:positive:original_cm|growth=recovered - original;recovery=(stretched - "
    "recovered) / (stretched - original) * 100|rib_recovered rib_bagged recovery >= 85|"
    "recovery_pct=v.quantize(recovery);growth_cm=v.quantize(growth, '0.1')|Rib recovery share "
    "after stretch against original width..",
    "knit-intarsia-ends|colour_blocks:i ends_per_block:i garments:i|"
    "blocks:positive_int:colour_blocks,ends:positive_int:ends_per_block,"
    "garments:positive_int:garments|per_garment=blocks * ends;total=per_garment * garments|"
    "intarsia_complex intarsia_simple per_garment > 40|ends_per_garment=per_garment;"
    "total_ends=total|Intarsia yarn ends to secure across a garment batch..",
    "knit-jacquard-float|float_wales:i wale_spacing_mm|wales:positive_int:float_wales,"
    "spacing:positive:wale_spacing_mm|float_mm=wales * spacing|float_snag_risk float_safe "
    "float_mm > 12|float_length_mm=v.quantize(float_mm, '0.1');float_wales=wales|Jacquard "
    "float length from wale count and spacing..",
    "knit-cable-cross|cross_wales:i cable_width_cm|wales:positive_int:cross_wales,"
    "width:positive:cable_width_cm|per_cm=wales / width|cable_raised cable_flat per_cm > 3|"
    "cross_wales_per_cm=v.quantize(per_cm);cable_width_cm=v.quantize(width, '0.1')|Cable cross "
    "density against cable width for relief depth..",
    "knit-shrink-relax|knitted_length_cm relaxed_length_cm|knitted:positive:knitted_length_cm,"
    "relaxed:positive:relaxed_length_cm|change=relaxed - knitted;share=change / knitted * 100|"
    "relax_shrinks relax_stable share < -5|length_change_cm=v.quantize(change, '0.1');"
    "relaxation_pct=v.quantize(share)|Relaxation shrinkage share from machine to relaxed "
    "length..",
    "knit-linking-rate|links:i minutes_per_link operators:i|links:positive_int:links,"
    "minutes:positive:minutes_per_link,operators:positive_int:operators|total=links * minutes;"
    "hours=total / 60 / operators|linking_bottleneck linking_flowing hours > 8|"
    "total_linking_minutes=v.quantize(total);hours_per_operator=v.quantize(hours)|Linking "
    "minutes and operator hours to close garment seams..",
    "knit-steam-set|steam_seconds garment_kg steam_kg_per_hour|seconds:positive:steam_seconds,"
    "garment:positive:garment_kg,rate:positive:steam_kg_per_hour|steam_kg=rate * seconds / "
    "3600;per_kg=steam_kg / garment|steam_heavy steam_lean per_kg > Decimal('0.5')|"
    "steam_per_garment_kg=v.quantize(steam_kg, '0.001');steam_per_kg=v.quantize(per_kg, "
    "'0.001')|Steam consumed per garment at stated boiler rate..",
    "knit-pilling-grade|pills:i area_cm2 grade_limit_per_cm2|pills:nonnegative_int:pills,"
    "area:positive:area_cm2,limit:positive:grade_limit_per_cm2|density=pills / area|"
    "pilling_fail pilling_pass density > limit|pills_per_cm2=v.quantize(density, '0.001');"
    "pill_count=pills|Pill density against a stated grade limit per area..",
    "knit-needle-breakage|broken_needles:i courses:i needles:i|"
    "broken:nonnegative_int:broken_needles,courses:positive_int:courses,"
    "needles:positive_int:needles|rate=Decimal(broken * 1000) / courses;share=Decimal(broken) "
    "/ needles * 100|needle_wear_high needle_wear_normal rate > 2|"
    "breaks_per_1000_courses=v.quantize(rate, '0.001');bed_share_pct=v.quantize(share)|Needle "
    "breakage rate per thousand courses on the bed..",
)

KNITWEAR_MODELS_CALCS: tuple[Calc, ...] = C.calcs
