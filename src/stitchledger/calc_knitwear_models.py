"""Flatbed knitwear arithmetic: gauge, loop, density and linking.

Knitted panels are counted in courses and wales before they
are weighed; each calculator states its counting model.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

KNITWEAR_MODELS_CALCS = model_rows("production",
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

LINGERIE_MODELS_CALCS = model_rows("production",
    "lingerie-underwire-length|cup_arc_cm wire_allowance_cm|arc:positive:cup_arc_cm,"
    "allowance:positive:wire_allowance_cm|wire=arc + allowance * 2|wire_long wire_standard "
    "wire > 28|wire_length_cm=v.quantize(wire, '0.1');arc_share_pct=pct(arc, wire)|Underwire "
    "length from cup arc plus channel allowance..",
    "lingerie-band-stretch|band_rest_cm band_stretched_cm|rest:positive:band_rest_cm,"
    "stretched:positive:band_stretched_cm|stretch=(stretched - rest) / rest * 100|band_firm "
    "band_soft stretch < 25|band_stretch_pct=v.quantize(stretch);"
    "extension_cm=v.quantize(stretched - rest, '0.1')|Band stretch share from rest to "
    "stretched length..",
    "lingerie-strap-load|bust_weight_kg strap_width_mm|weight:positive:bust_weight_kg,"
    "width:positive:strap_width_mm|per_strap=weight / 2;per_mm=per_strap * 1000 / width|"
    "strap_digging strap_comfortable per_mm > 90|load_per_strap_kg=v.quantize(per_strap, "
    "'0.001');grams_per_mm=v.quantize(per_mm, '0.1')|Strap load per millimetre of strap width "
    "at bust weight..",
    "lingerie-cup-volume|cup_depth_cm cup_width_cm cup_height_cm|depth:positive:cup_depth_cm,"
    "width:positive:cup_width_cm,height:positive:cup_height_cm|volume=Decimal('0.5236') * "
    "depth * width * height|cup_full cup_shallow volume > 600|cup_volume_ml=v.quantize(volume, "
    "'0.1');depth_share_pct=pct(depth, width)|Cup volume estimate from depth, width and height "
    "ellipsoid..",
    "lingerie-elastic-tension|elastic_width_mm extension_bp:bp force_n|"
    "width:positive:elastic_width_mm,extension:bp_frac:extension_bp,force:positive:force_n|"
    "per_mm=force / width;modulus=force / extension|elastic_harsh elastic_gentle per_mm > "
    "Decimal('0.4')|tension_n_per_mm=v.quantize(per_mm, '0.001');modulus_n=v.quantize(modulus)|"
    "Elastic tension per millimetre at stated extension..",
    "lingerie-lace-consumption|lace_length_m garments:i waste_bp:bp|"
    "lace:positive:lace_length_m,garments:positive_int:garments,waste:bp_frac:waste_bp|"
    "net=lace / garments;gross=net * (1 + waste)|lace_heavy_use lace_lean_use gross > 2|"
    "net_lace_m=v.quantize(net, '0.001');gross_lace_m=v.quantize(gross, '0.001')|Lace metres "
    "per garment including cutting waste..",
    "lingerie-hook-eye-rows|rows:i hook_spacing_mm band_depth_mm|rows:positive_int:rows,"
    "spacing:positive:hook_spacing_mm,depth:positive:band_depth_mm|column=rows * spacing;"
    "share=column / depth * 100|closure_deep closure_shallow share > 90|"
    "column_depth_mm=v.quantize(column, '0.1');band_share_pct=v.quantize(share)|Hook-and-eye "
    "column depth against band depth..",
    "lingerie-moulded-cup-yield|foam_sheets:i cups_per_sheet:i reject_bp:bp|"
    "sheets:positive_int:foam_sheets,per_sheet:positive_int:cups_per_sheet,"
    "rejects:bp_frac:reject_bp|gross=sheets * per_sheet;good=Decimal(gross) * (1 - rejects)|"
    "moulding_efficient moulding_wasteful rejects < Decimal('0.05')|gross_cups=gross;"
    "good_cups=v.quantize(good, '1')|Moulded cups yielded per foam sheet after rejects..",
    "lingerie-seam-bulk|layers:i layer_thickness_mm|layers:positive_int:layers,"
    "thickness:positive:layer_thickness_mm|bulk=layers * thickness|seam_bulky seam_flat bulk > "
    "3|seam_bulk_mm=v.quantize(bulk, '0.001');layer_count=layers|Seam bulk thickness across "
    "stacked lingerie layers..",
    "lingerie-powernet-modulus|force_n extension_cm width_cm|force:positive:force_n,"
    "extension:positive:extension_cm,width:positive:width_cm|modulus=force / extension;"
    "per_cm=force / width|powernet_firm powernet_soft modulus > 2|"
    "modulus_n_per_cm=v.quantize(modulus, '0.001');force_per_cm_width=v.quantize(per_cm, "
    "'0.001')|Powernet modulus from force over extension and width..",
    "lingerie-apex-position|apex_height_cm cup_height_cm|apex:positive:apex_height_cm,"
    "cup:positive:cup_height_cm|share=apex / cup * 100|apex_high apex_centred share > 60|"
    "apex_share_pct=v.quantize(share);apex_height_cm=v.quantize(apex, '0.1')|Apex height share "
    "of cup height for pattern balance..",
    "lingerie-gore-width|gore_cm bust_spacing_cm|gore:positive:gore_cm,"
    "spacing:positive:bust_spacing_cm|share=gore / spacing * 100|gore_wide gore_narrow share > "
    "15|gore_share_pct=v.quantize(share);gore_width_cm=v.quantize(gore, '0.1')|Centre gore "
    "width against bust point spacing..",
    "lingerie-wire-channel|channel_width_mm wire_diameter_mm|channel:positive:channel_width_mm,"
    "wire:positive:wire_diameter_mm|clearance=channel - wire;share=clearance / wire * 100|"
    "channel_loose channel_snug share > 60|clearance_mm=v.quantize(clearance, '0.001');"
    "clearance_share_pct=v.quantize(share)|Wire channel clearance over wire diameter for "
    "insertion..",
    "lingerie-brief-leg-elastic|leg_opening_cm elastic_rest_cm|opening:positive:leg_opening_cm,"
    "elastic:positive:elastic_rest_cm|ease=(elastic - opening) / opening * 100|leg_tight "
    "leg_relaxed ease < -15|negative_ease_pct=v.quantize(ease);"
    "elastic_length_cm=v.quantize(elastic, '0.1')|Leg elastic negative ease against opening "
    "circumference..",
    "lingerie-adjuster-slip|strap_load_n friction_bp:bp|load:positive:strap_load_n,"
    "friction:bp_frac:friction_bp|holding=load * friction;slip=load - holding|adjuster_slips "
    "adjuster_holds slip > holding|holding_force_n=v.quantize(holding, '0.001');"
    "slip_force_n=v.quantize(slip, '0.001')|Adjuster holding force from strap load and "
    "friction share..",
    "lingerie-size-ratio|units_by_size total_units:i|units:positive_int:units_by_size,"
    "total:positive_int:total_units|share=Decimal(units) / total * 100|size_core size_tail "
    "share >= 15|size_share_pct=v.quantize(share);other_units=total - units|Size ratio share "
    "of a production run for one size..",
)
