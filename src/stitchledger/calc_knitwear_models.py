"""Flatbed knitwear arithmetic: gauge, loop, density and linking.

Knitted panels are counted in courses and wales before they
are weighed; each calculator states its counting model.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

KNITWEAR_MODELS_CALCS = model_rows(
    "production",
    "knit-gauge-needles|gauge_per_inch bed_width_inch|gauge:positive,width:positive|"
    "needles=gauge * width|knit_fine_gauge knit_coarse_gauge gauge >= 12|"
    "needle_count~1=needles;pitch_mm~0.001=Decimal('25.4') / gauge|Working needles "
    "across a flatbed machine bed width..",
    "knit-loop-length|yarn_m courses:i wales:i|yarn:positive,courses:positive_int,"
    "wales:positive_int|loops=courses * wales;loop_mm=yarn * 1000 / loops|loop_long "
    "loop_tight loop_mm > 6|loop_length_mm~0.001=loop_mm;total_loops=loops|Loop length "
    "from yarn consumed over stated courses and wales..",
    "knit-course-density|courses:i length_cm|courses:positive_int,length:positive|"
    "per_cm=courses / length;row_mm=length * 10 / courses|knit_dense_rows "
    "knit_open_rows per_cm > 8|courses_per_cm~=per_cm;row_height_mm~0.001=row_mm|"
    "Courses per centimetre and row height from knitted length..",
    "knit-wale-density|wales:i width_cm|wales:positive_int,width:positive|per_cm=wales "
    "/ width;spacing=width * 10 / wales|knit_dense_wales knit_open_wales per_cm > 7|"
    "wales_per_cm~=per_cm;wale_spacing_mm~0.001=spacing|Wales per centimetre and wale "
    "spacing from panel width..",
    "knit-panel-set-weight|panel_area_m2 fabric_gsm panels:i|area:positive,"
    "gsm:positive,panels:positive_int|each_g=area * gsm;total_g=each_g * panels|"
    "knit_heavy_panel knit_light_panel each_g > 250|panel_weight_g~0.1=each_g;"
    "set_weight_g~0.1=total_g|Panel weight across a garment set at stated fabric "
    "weight..",
    "knit-yarn-order|garments:i yarn_g_per_garment waste_bp:bp|garments:positive_int,"
    "per_garment:positive,waste:bp_frac|net_kg=garments * per_garment / 1000;"
    "gross_kg=net_kg * (1 + waste)|yarn_order_large yarn_order_standard gross_kg > 500|"
    "net_yarn_kg~=net_kg;gross_yarn_kg~=gross_kg|Yarn to order including knitting "
    "waste allowance..",
    "knit-machine-hours|courses:i courses_per_minute garments:i|courses:positive_int,"
    "speed:positive,garments:positive_int|minutes_each=courses / speed;"
    "hours=minutes_each * garments / 60|knit_capacity_tight knit_capacity_open hours > "
    "160|minutes_per_garment~0.1=minutes_each;machine_hours~=hours|Machine hours for a "
    "garment batch at carriage speed..",
    "knit-rib-recovery-share|stretched_cm recovered_cm original_cm|stretched:positive,"
    "recovered:positive,original:positive|growth=recovered - original;"
    "recovery=(stretched - recovered) / (stretched - original) * 100|rib_recovered "
    "rib_bagged recovery >= 85|recovery_pct~=recovery;growth_cm~0.1=growth|Rib "
    "recovery share after stretch against original width..",
    "knit-intarsia-ends|colour_blocks:i ends_per_block:i garments:i|"
    "blocks:positive_int,ends:positive_int,garments:positive_int|per_garment=blocks * "
    "ends;total=per_garment * garments|intarsia_complex intarsia_simple per_garment > "
    "40|ends_per_garment=per_garment;total_ends=total|Intarsia yarn ends to secure "
    "across a garment batch..",
    "knit-jacquard-float|float_wales:i wale_spacing_mm|wales:positive_int,"
    "spacing:positive|float_mm=wales * spacing|float_snag_risk float_safe float_mm > "
    "12|float_length_mm~0.1=float_mm;float_wales=wales|Jacquard float length from wale "
    "count and spacing..",
    "knit-cable-cross|cross_wales:i cable_width_cm|wales:positive_int,width:positive|"
    "per_cm=wales / width|cable_raised cable_flat per_cm > 3|"
    "cross_wales_per_cm~=per_cm;cable_width_cm~0.1=width|Cable cross density against "
    "cable width for relief depth..",
    "knit-shrink-relax|knitted_length_cm relaxed_length_cm|knitted:positive,"
    "relaxed:positive|change=relaxed - knitted;share=change / knitted * 100|"
    "relax_shrinks relax_stable share < -5|length_change_cm~0.1=change;"
    "relaxation_pct~=share|Relaxation shrinkage share from machine to relaxed length..",
    "knit-linking-rate|links:i minutes_per_link operators:i|links:positive_int,"
    "minutes:positive,operators:positive_int|total=links * minutes;hours=total / 60 / "
    "operators|linking_bottleneck linking_flowing hours > 8|"
    "total_linking_minutes~=total;hours_per_operator~=hours|Linking minutes and "
    "operator hours to close garment seams..",
    "knit-steam-set|steam_seconds garment_kg steam_kg_per_hour|seconds:positive,"
    "garment:positive,rate:positive|steam_kg=rate * seconds / 3600;per_kg=steam_kg / "
    "garment|steam_heavy steam_lean per_kg > Decimal('0.5')|"
    "steam_per_garment_kg~0.001=steam_kg;steam_per_kg~0.001=per_kg|Steam consumed per "
    "garment at stated boiler rate..",
    "knit-pilling-grade|pills:i area_cm2 grade_limit_per_cm2|pills:nonnegative_int,"
    "area:positive,limit:positive|density=pills / area|pilling_fail pilling_pass "
    "density > limit|pills_per_cm2~0.001=density;pill_count=pills|Pill density against "
    "a stated grade limit per area..",
    "knit-needle-breakage|broken_needles:i courses:i needles:i|broken:nonnegative_int,"
    "courses:positive_int,needles:positive_int|rate=Decimal(broken * 1000) / courses;"
    "share=Decimal(broken) / needles * 100|needle_wear_high needle_wear_normal rate > "
    "2|breaks_per_1000_courses~0.001=rate;bed_share_pct~=share|Needle breakage rate "
    "per thousand courses on the bed..",
)

LINGERIE_MODELS_CALCS = model_rows(
    "production",
    "lingerie-underwire-length|cup_arc_cm wire_allowance_cm|arc:positive,"
    "allowance:positive|wire=arc + allowance * 2|wire_long wire_standard wire > 28|"
    "wire_length_cm~0.1=wire;arc_share_pct=pct(arc, wire)|Underwire length from cup "
    "arc plus channel allowance..",
    "lingerie-band-stretch|band_rest_cm band_stretched_cm|rest:positive,"
    "stretched:positive|stretch=(stretched - rest) / rest * 100|band_firm band_soft "
    "stretch < 25|band_stretch_pct~=stretch;extension_cm~0.1=stretched - rest|Band "
    "stretch share from rest to stretched length..",
    "lingerie-strap-load|bust_weight_kg strap_width_mm|weight:positive,width:positive|"
    "per_strap=weight / 2;per_mm=per_strap * 1000 / width|strap_digging "
    "strap_comfortable per_mm > 90|load_per_strap_kg~0.001=per_strap;"
    "grams_per_mm~0.1=per_mm|Strap load per millimetre of strap width at bust weight..",
    "lingerie-cup-volume|cup_depth_cm cup_width_cm cup_height_cm|depth:positive,"
    "width:positive,height:positive|volume=Decimal('0.5236') * depth * width * height|"
    "cup_full cup_shallow volume > 600|cup_volume_ml~0.1=volume;"
    "depth_share_pct=pct(depth, width)|Cup volume estimate from depth, width and "
    "height ellipsoid..",
    "lingerie-elastic-tension|elastic_width_mm extension_bp:bp force_n|width:positive,"
    "extension:bp_frac,force:positive|per_mm=force / width;modulus=force / extension|"
    "elastic_harsh elastic_gentle per_mm > Decimal('0.4')|"
    "tension_n_per_mm~0.001=per_mm;modulus_n~=modulus|Elastic tension per millimetre "
    "at stated extension..",
    "lingerie-lace-consumption|lace_length_m garments:i waste_bp:bp|lace:positive,"
    "garments:positive_int,waste:bp_frac|net=lace / garments;gross=net * (1 + waste)|"
    "lace_heavy_use lace_lean_use gross > 2|net_lace_m~0.001=net;"
    "gross_lace_m~0.001=gross|Lace metres per garment including cutting waste..",
    "lingerie-hook-eye-rows|rows:i hook_spacing_mm band_depth_mm|rows:positive_int,"
    "spacing:positive,depth:positive|column=rows * spacing;share=column / depth * 100|"
    "closure_deep closure_shallow share > 90|column_depth_mm~0.1=column;"
    "band_share_pct~=share|Hook-and-eye column depth against band depth..",
    "lingerie-moulded-cup-yield|foam_sheets:i cups_per_sheet:i reject_bp:bp|"
    "sheets:positive_int,per_sheet:positive_int,rejects:bp_frac|gross=sheets * "
    "per_sheet;good=Decimal(gross) * (1 - rejects)|moulding_efficient "
    "moulding_wasteful rejects < Decimal('0.05')|gross_cups=gross;good_cups~1=good|"
    "Moulded cups yielded per foam sheet after rejects..",
    "lingerie-seam-bulk|layers:i layer_thickness_mm|layers:positive_int,"
    "thickness:positive|bulk=layers * thickness|seam_bulky seam_flat bulk > 3|"
    "seam_bulk_mm~0.001=bulk;layer_count=layers|Seam bulk thickness across stacked "
    "lingerie layers..",
    "lingerie-powernet-modulus|force_n extension_cm width_cm|force:positive,"
    "extension:positive,width:positive|modulus=force / extension;per_cm=force / width|"
    "powernet_firm powernet_soft modulus > 2|modulus_n_per_cm~0.001=modulus;"
    "force_per_cm_width~0.001=per_cm|Powernet modulus from force over extension and "
    "width..",
    "lingerie-apex-position|apex_height_cm cup_height_cm|apex:positive,cup:positive|"
    "share=apex / cup * 100|apex_high apex_centred share > 60|apex_share_pct~=share;"
    "apex_height_cm~0.1=apex|Apex height share of cup height for pattern balance..",
    "lingerie-gore-width|gore_cm bust_spacing_cm|gore:positive,spacing:positive|"
    "share=gore / spacing * 100|gore_wide gore_narrow share > 15|gore_share_pct~=share;"
    "gore_width_cm~0.1=gore|Centre gore width against bust point spacing..",
    "lingerie-wire-channel|channel_width_mm wire_diameter_mm|channel:positive,"
    "wire:positive|clearance=channel - wire;share=clearance / wire * 100|channel_loose "
    "channel_snug share > 60|clearance_mm~0.001=clearance;clearance_share_pct~=share|"
    "Wire channel clearance over wire diameter for insertion..",
    "lingerie-brief-leg-elastic|leg_opening_cm elastic_rest_cm|opening:positive,"
    "elastic:positive|ease=(elastic - opening) / opening * 100|leg_tight leg_relaxed "
    "ease < -15|negative_ease_pct~=ease;elastic_length_cm~0.1=elastic|Leg elastic "
    "negative ease against opening circumference..",
    "lingerie-adjuster-slip|strap_load_n friction_bp:bp|load:positive,friction:bp_frac|"
    "holding=load * friction;slip=load - holding|adjuster_slips adjuster_holds slip > "
    "holding|holding_force_n~0.001=holding;slip_force_n~0.001=slip|Adjuster holding "
    "force from strap load and friction share..",
    "lingerie-size-ratio|units_by_size total_units:i|units:positive_int,"
    "total:positive_int|share=Decimal(units) / total * 100|size_core size_tail share "
    ">= 15|size_share_pct~=share;other_units=total - units|Size ratio share of a "
    "production run for one size..",
)
