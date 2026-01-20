"""Sewing-operation arithmetic: stitch, seam and machine settings.

The sewing floor states its settings as numbers: stitches per
centimetre, bobbin capacity against seam length, needle heat at
speed. These calculators turn those settings into the strength,
grin and stoppage figures a line supervisor can act on before the
bundle reaches inspection.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

SEWING_OPS_MODEL_CALCS = model_rows("production",
    "thread-tension-balance|needle_tension_cn bobbin_tension_cn|"
    "needle_tension:positive:needle_tension_cn,bobbin_tension:positive:bobbin_tension_cn|"
    "tension_ratio=needle_tension / bobbin_tension;"
    "verdict='needle_tight' if tension_ratio > Decimal('2.5') else 'bobbin_tight' if "
    "tension_ratio < Decimal('1.5') else 'balanced_lock'|"
    "=verdict|tension_ratio=v.quantize(tension_ratio, '0.0001');"
    "total_tension_cn=v.quantize(needle_tension + bobbin_tension);"
    "ratio_over_two=v.quantize(tension_ratio - 2, '0.0001')|"
    "Needle-to-bobbin tension balance for a lockstitch seam.",
    "stitch-length-strength|stitches_per_cm thread_strength_n seam_length_cm|"
    "density:positive:stitches_per_cm,thread_strength:positive:thread_strength_n,"
    "seam_length:positive:seam_length_cm|stitches=density * seam_length|dense_stitch "
    "standard_stitch density > 6|stitches_in_seam=ceil(stitches);"
    "thread_load_capacity_n=v.quantize(density * thread_strength);"
    "stitch_length_mm=v.quantize(Decimal(10) / density)|Seam strength from stitch density and "
    "single-thread strength.~More stitches share the load until needle holes weaken the cloth "
    "itself, the estimate counts thread breaks only, so it is the ceiling the fabric strength "
    "then has to survive.",
    "seam-grin-risk|seam_allowance_cm fabric_weight_gsm tension_bp:bp|"
    "allowance:positive:seam_allowance_cm,fabric_gsm:positive:fabric_weight_gsm,"
    "tension:bp_frac:tension_bp|grin_index=fabric_gsm / 100 * tension / allowance|grin_risk "
    "seam_closed grin_index > 2|grin_index=v.quantize(grin_index, '0.0001');"
    "allowance_mm=v.quantize(allowance * 10);tension_pct=v.quantize(tension * 100)|Seam grin "
    "exposure from allowance, cloth weight and tension.~Grin shows thread when the seam opens "
    "under load, narrow allowances on heavy cloth with high thread tension grin first, scored "
    "here as the allowance the seam can afford to lose.",
    "needle-heat-risk|speed_spm fabric_layers:i needle_size_nm|speed:positive:speed_spm,"
    "layer_count:positive_int:fabric_layers,needle_nm:positive:needle_size_nm|heat_index=speed "
    "* layer_count / (needle_nm * 100)|melt_risk cool_running heat_index > 12|"
    "heat_index=v.quantize(heat_index, '0.0001');stitches_per_second=v.quantize(speed / 60);"
    "layer_speed_product=v.quantize(speed * layer_count, '1')|Needle heating exposure from "
    "speed, layers and needle size.~Friction heat rises with speed and ply count and falls "
    "with a heavier needle's mass, synthetic cloth melts at the needle hole long before the "
    "thread breaks, so the index gates the speed.",
    "seam-pucker-index|stitches_per_cm thread_tension_cn fabric_gsm|"
    "pucker_density:positive:stitches_per_cm,pucker_tension:positive:thread_tension_cn,"
    "pucker_gsm:positive:fabric_gsm|pucker_index=pucker_density * pucker_tension / pucker_gsm|"
    "pucker_risk flat_seam pucker_index > 2|pucker_index=v.quantize(pucker_index, '0.0001');"
    "tension_per_gsm=v.quantize(pucker_tension / pucker_gsm, '0.0001');"
    "density_over_gsm=v.quantize(pucker_density * 100 / pucker_gsm)|Seam pucker exposure from "
    "density, tension and cloth weight.~Pucker is the cloth gathering along a tight stitch "
    "line, light cloth at high density and tension puckers first, and the index ranks settings "
    "before a trial seam is sewn and washed.",
    "bartack-density-strength|bartack_stitches:i thread_strength_n bartack_length_mm|"
    "stitch_count:positive_int:bartack_stitches,thread_strength:positive:thread_strength_n,"
    "bartack_length:positive:bartack_length_mm|holding=Decimal(stitch_count) * thread_strength "
    "* Decimal('0.7')|anchor_strong anchor_light holding >= 300|"
    "holding_strength_n=v.quantize(holding);stitches_per_mm=v.quantize(Decimal(stitch_count) / "
    "bartack_length);strength_per_mm_n=v.quantize(holding / bartack_length)|Bartack holding "
    "strength from stitch count and thread strength.~A bartack anchors pocket corners and belt "
    "loops, its strength is the stitches sharing the pull, discounted because the end stitches "
    "carry more than their share at failure.",
    "snap-pull-margin|snap_pull_n required_pull_n snaps:i|snap_pull:positive:snap_pull_n,"
    "required_pull:positive:required_pull_n,snap_count:positive_int:snaps|margin=snap_pull - "
    "required_pull|snap_weak snap_holds margin < 0|pull_margin_n=v.quantize(margin);"
    "margin_pct=v.quantize(margin * 100 / required_pull);"
    "garment_pull_total_n=v.quantize(snap_pull * snap_count)|Snap fastener pull margin against "
    "the buyer requirement.~Children's wear snaps must open under a stated force yet survive "
    "wear, the margin states how far the tested pull sits above the requirement across every "
    "snap on the garment.",
    "eyelet-spacing-load|eyelet_spacing_cm load_per_eyelet_n eyelets:i|"
    "eyelet_spacing:positive:eyelet_spacing_cm,load_each:positive:load_per_eyelet_n,"
    "eyelet_count:positive_int:eyelets|edge_length=eyelet_spacing * (eyelet_count - 1) if "
    "eyelet_count > 1 else Decimal(0)|tear_out_risk load_spread eyelet_spacing < 2|"
    "total_load_n=v.quantize(load_each * eyelet_count);edge_length_cm=v.quantize(edge_length);"
    "load_per_cm_n=v.quantize(load_each / eyelet_spacing)|Lacing load shared across eyelets at "
    "the stated spacing.~Eyelets tear out when spacing crowds the load into little cloth, "
    "total load and load per centimetre of edge state whether the spacing or the eyelet size "
    "is the weak point.",
    "knit-panel-stitch-count|courses_per_cm wales_per_cm panel_width_cm panel_length_cm|"
    "courses:positive:courses_per_cm,wales:positive:wales_per_cm,"
    "width_cm:positive:panel_width_cm,length_cm:positive:panel_length_cm|rows=courses * "
    "length_cm;needles=wales * width_cm;loops=rows * needles|panel_large panel_standard loops "
    "> 200000|course_rows=v.quantize(rows, '1');needle_wales=v.quantize(needles, '1');"
    "total_loops=v.quantize(loops, '1');loops_per_cm2=v.quantize(courses * wales)|Total loops "
    "in a knitted panel from course and wale density.~Course density times panel length is the "
    "row count and wale density times width the needle count, their product is the loop count "
    "every yarn and time estimate for the panel starts from.",
    "knit-yarn-consumption|total_loops:i loop_length_mm yarn_tex|"
    "loops:positive_int:total_loops,loop_mm:positive:loop_length_mm,tex:positive:yarn_tex|"
    "metres=Decimal(loops) * loop_mm / 1000;grams=metres * tex / 1000|yarn_heavy yarn_standard "
    "grams > 500|yarn_metres=v.quantize(metres, '0.1');yarn_grams=v.quantize(grams, '0.1');"
    "grams_per_thousand_loops=v.quantize(grams * 1000 / loops, '0.001')|Yarn metres and grams "
    "for a loop count at a stated loop length.~Loop length is the yarn in one stitch, times "
    "the loop count it is the panel's yarn length, and tex (grams per kilometre) turns length "
    "into the weight the store issues against.",
    "knit-panel-weight|panel_width_cm panel_length_cm gsm|width_cm:positive:panel_width_cm,"
    "length_cm:positive:panel_length_cm,gsm:positive:gsm|area_m2=width_cm * length_cm / 10000;"
    "grams=area_m2 * gsm|panel_heavy panel_light grams > 400|area_m2=v.quantize(area_m2, "
    "'0.0001');panel_grams=v.quantize(grams, '0.1');grams_per_metre_width=v.quantize(grams / "
    "(width_cm / 100), '0.1')|Panel weight from dimensions and fabric grams per square "
    "metre.~Area times GSM is the panel weight the linking and packing stages handle, stated "
    "per panel it checks the yarn issue against what actually came off the machine.",
    "knit-machine-needle-count|gauge:i bed_width_inches|gauge:positive_int:gauge,"
    "bed_inches:positive:bed_width_inches|pitch_mm=Decimal('25.4') / gauge;"
    "needles=Decimal(gauge) * bed_inches|fine_gauge coarse_gauge gauge >= 14|"
    "pitch_mm=v.quantize(pitch_mm, '0.001');needle_count=v.quantize(needles, '1');"
    "max_panel_cm=v.quantize(bed_inches * Decimal('2.54'), '0.1')|Needle pitch and count for a "
    "flat-bed gauge and bed width.~Gauge is needles per inch, so pitch is the inch divided by "
    "gauge, bed width times gauge is the needle count that caps panel width before fashioning "
    "marks are even considered.",
    "knit-linking-capacity|panels:i linking_minutes_each operators:i|"
    "panels:positive_int:panels,minutes_each:positive:linking_minutes_each,"
    "operators:positive_int:operators|total_minutes=Decimal(panels) * minutes_each;"
    "elapsed=total_minutes / operators|linking_bottleneck linking_held elapsed > 480|"
    "total_linking_minutes=v.quantize(total_minutes, '0.1');elapsed_minutes=v.quantize(elapsed,"
    " '0.1');panels_per_operator=v.quantize(Decimal(panels) / operators)|Linking hours and "
    "elapsed shift share for a panel batch.~Linking is hand-paced work after the machine, "
    "total minutes over operators is elapsed time, and against a shift it states whether "
    "linking or knitting gates the order.",
    "bobbin-capacity-plan|bobbin_thread_m seam_length_m garments:i waste_bp:bp=500|"
    "bobbin_thread:positive:bobbin_thread_m,seam_length:positive:seam_length_m,"
    "garment_count:positive_int:garments,waste:bp_frac:waste_bp|thread_per_garment=seam_length "
    "* (1 + waste);per_bobbin=floor(bobbin_thread / thread_per_garment);!2:out_of_range:one "
    "garment seam exceeds a full bobbin:seam_length_m:per_bobbin < 1|frequent_changes long_run "
    "per_bobbin < 10|garments_per_bobbin=per_bobbin;"
    "bobbins_for_order=ceil(Decimal(garment_count) / per_bobbin);"
    "thread_per_garment_m=v.quantize(thread_per_garment)|Garments per bobbin and bobbin "
    "changes across an order.~A bobbin change mid-seam is a join the buyer can see, planning "
    "garments per bobbin against the order size states how many changes the line will make and "
    "where to schedule them.",
    "knit-shrinkage-allowance|finished_length_cm shrinkage_bp:bp|"
    "finished:positive:finished_length_cm,shrink:bp_frac:shrinkage_bp|"
    "!2:out_of_range:shrinkage cannot reach the whole panel:shrinkage_bp:shrink >= 1;"
    "knit_length=finished / (1 - shrink)|shrinkage_high shrinkage_held shrink > "
    "Decimal('0.08')|knit_length_cm=v.quantize(knit_length);"
    "allowance_cm=v.quantize(knit_length - finished);retained_pct=v.quantize((1 - shrink) * "
    "100)|Knit length to produce so the washed panel meets finished size.~Shrinkage is stated "
    "on the knitted length, so the allowance divides by the retained share rather than adding "
    "the same percentage to the finished length, which would undershoot.",
    "knit-rib-recovery|original_cm stretched_cm recovered_cm|original:positive:original_cm,"
    "stretched:positive:stretched_cm,recovered:positive:recovered_cm|!2:out_of_range:stretched "
    "length must exceed original:stretched_cm:stretched <= original;!2:out_of_range:recovered "
    "length cannot shrink below original:recovered_cm:recovered < original;imposed=stretched - "
    "original;regained=stretched - recovered;recovery=regained / imposed|rib_baggy "
    "rib_recovers recovery < Decimal('0.85')|recovery_pct=v.quantize(recovery * 100);"
    "residual_growth_cm=v.quantize(recovered - original);stretch_pct=v.quantize(imposed * 100 "
    "/ original)|Rib recovery share after a stated stretch and release.~Recovery is the "
    "regained extension over the imposed extension, a rib that keeps most of its stretch bags "
    "at cuffs and hems however good the panel body looks off the machine.",
    "knit-stitch-time|total_loops:i machine_speed_spm:i efficiency_bp:bp|"
    "loops:positive_int:total_loops,speed:positive_int:machine_speed_spm,"
    "efficiency:bp_frac:efficiency_bp|!2:out_of_range:efficiency must be "
    "positive:efficiency_bp:efficiency <= 0;raw_minutes=Decimal(loops) / speed;"
    "planned=raw_minutes / efficiency|panel_slow panel_quick planned > 60|"
    "raw_minutes=v.quantize(raw_minutes);planned_minutes=v.quantize(planned);"
    "panels_per_shift=v.quantize(Decimal(480) / planned)|Machine minutes for a loop count at "
    "speed and efficiency.~Nameplate stitches per minute overstates a shift, dividing by the "
    "efficiency share states the minutes the panel really occupies the bed, which is what "
    "capacity planning consumes.",
    "presser-foot-pressure|spring_force_n foot_area_cm2 fabric_layers:i|"
    "spring_force:positive:spring_force_n,foot_area:positive:foot_area_cm2,"
    "layer_count:positive_int:fabric_layers|pressure=spring_force / foot_area|='marking_risk' "
    "if pressure > 8 else 'feeding' if pressure >= 2 else 'ply_creep'|"
    "foot_pressure_n_cm2=v.quantize(pressure, '0.0001');pressure_per_layer=v.quantize(pressure "
    "/ layer_count, '0.0001');force_per_layer_n=v.quantize(spring_force / layer_count)|"
    "Presser-foot pressure over the stated foot area and layers.~Too little pressure lets "
    "plies creep and the seam wanders, too much marks the face cloth. Pressure per layer is "
    "the setting a mechanic states when a new fabric reaches the line."
)

HOSIERY_SEWING_CALCS = model_rows("production",
    "hosiery-defect-rate|defects:i inspected_pairs:i limit_bp:bp|"
    "defects:nonnegative_int:defects,inspected:positive_int:inspected_pairs,limit:integer:limit_bp|"
    "rate_bp=defects * 10000 // inspected|hosiery_held hosiery_rejected rate_bp <= limit|"
    "defect_rate_bp=rate_bp;margin_bp=limit - rate_bp|"
    "Knitting defect rate against the hosiery quality limit.",
    "sleepwear-set-completeness|set_pieces:i garments:i|"
    "pieces:positive_int:set_pieces,garments:positive_int:garments|-|"
    "set_complete set_incomplete garments % pieces == 0|sets=garments // pieces;"
    "remainder=garments % pieces|Pieces per sleepwear set across the garment count.",
    "hosiery-welt-grip|elastic_power_cn required_cn|"
    "a:positive:elastic_power_cn,b:positive:required_cn|-|welt_holds welt_slips a>=b|"
    "margin_cn=v.quantize(a - b, '0.1')|Welt elastic power against the stay-up requirement.",
    "dance-leotard-stretch|leotard_stretch_bp:bp required_bp:bp|"
    "a:integer+dec:leotard_stretch_bp,b:integer+dec:required_bp|-|"
    "stretch_held stretch_restricts a>=b|margin_bp=a - b|"
    "Leotard fabric stretch against movement requirement.",
    "sleepwear-piping-share|piping_metres garment_metres|"
    "a:decimal:piping_metres,b:positive:garment_metres|-|piping_trimmed piping_plain a>0|"
    "piping_share_pct=pct(a, b)|Piping metres as a share of garment fabric metres.",
    "sleepwear-cuff-rib|cuff_rib_cm sleeve_length_cm|"
    "a:positive:cuff_rib_cm,b:positive:sleeve_length_cm|-|cuff_long cuff_standard a>=8|"
    "rib_share_pct=pct(a, b)|Rib cuff share of sleeve length.",
    "sleepwear-flame-spread|flame_spread_seconds:i required_seconds:i|"
    "a:positive_int+dec:flame_spread_seconds,b:positive_int+dec:required_seconds|-|"
    "flame_held flame_fast a>=b|margin_seconds=a - b|"
    "Flame spread time against the sleepwear requirement.",
    "dance-skirt-sweep|skirt_sweep_cm waist_cm|a:positive:skirt_sweep_cm,b:positive:waist_cm|"
    "-|skirt_flared skirt_straight a>=b*3|sweep_ratio=v.quantize(a / b, '0.001')|"
    "Dance skirt hem sweep flare beyond waist.",
    "dance-tights-denier|tights_denier:i required_denier:i|"
    "a:positive_int+dec:tights_denier,b:positive_int+dec:required_denier|-|"
    "tights_durable tights_fragile a>=b|margin_denier=a - b|"
    "Dance tights denier against durability requirement.",
    "hosiery-denier-per-filament|denier:i filaments:i|denier:positive_int:denier,"
    "filaments:positive_int:filaments|dpf=Decimal(denier) / filaments|microfibre "
    "standard_filament dpf < 1|denier_per_filament=v.quantize(dpf, '0.001')|Denier per "
    "filament from yarn denier and filament count..",
    "hosiery-knit-time|courses:i machine_speed_rpm:i feeders:i|courses:positive_int:courses,"
    "speed:positive_int:machine_speed_rpm,feeders:positive_int:feeders|"
    "minutes=Decimal(courses) / (speed * feeders)|knit_fast knit_slow minutes <= 3|"
    "minutes_per_sock=v.quantize(minutes, '0.01');pairs_per_hour=v.quantize(Decimal(30) / "
    "minutes, '0.1')|Knitting minutes from courses, machine speed and feeder count..",
    "hosiery-size-grading|leg_length_cm foot_length_cm size_step_cm|leg:positive:leg_length_cm,"
    "foot:positive:foot_length_cm,step:positive:size_step_cm|-|proportion_standard "
    "proportion_short_leg leg >= foot|leg_foot_ratio=v.quantize(leg / foot, '0.001');"
    "size_step_cm=v.quantize(step, '0.1')|Leg-to-foot proportion against the grading step..",
    "hosiery-toe-seam|toe_seam_mm thickness_limit_mm|seam:positive:toe_seam_mm,"
    "limit:positive:thickness_limit_mm|-|toe_flat toe_ridge seam <= limit|"
    "margin_mm=v.quantize(limit - seam, '0.01')|Toe seam thickness against the comfort limit..",
    "hosiery-boarding-length|boarded_length_cm spec_length_cm tolerance_cm|"
    "boarded:positive:boarded_length_cm,spec:positive:spec_length_cm,"
    "tolerance:positive:tolerance_cm|-|boarding_held boarding_off abs(boarded - spec) <= "
    "tolerance|deviation_cm=v.quantize(boarded - spec, '0.1')|Boarded leg length against "
    "specification within tolerance..",
    "hosiery-dye-liquor|pairs:i dye_liquor_litres_per_pair|pairs:positive_int:pairs,"
    "per_pair:positive:dye_liquor_litres_per_pair|total=per_pair * pairs|dye_bulk dye_standard "
    "total > 1000|total_litres=v.quantize(total, '0.1')|Dye liquor volume for the pair count "
    "at the stated ratio..",
    "sleepwear-warmth-weight|fabric_gsm:i tog_rating|gsm:positive_int:fabric_gsm,"
    "tog:decimal:tog_rating|-|sleep_warm sleep_light tog >= 2|tog_per_100gsm=v.quantize(tog * "
    "100 / gsm, '0.01')|Sleepwear warmth tog per fabric weight..",
    "sleepwear-waistband-pressure|waistband_pressure_cn limit_cn|"
    "pressure:positive:waistband_pressure_cn,limit:positive:limit_cn|-|waistband_comfortable "
    "waistband_tight pressure <= limit|margin_cn=v.quantize(limit - pressure, '0.1')|Pyjama "
    "waistband pressure against the comfort limit..",
    "sleepwear-button-spacing|button_spacing_cm placket_length_cm|"
    "spacing:positive:button_spacing_cm,placket:positive:placket_length_cm|buttons=int(placket "
    "/ spacing) + 1|buttons_dense buttons_standard spacing < 8|buttons=buttons|Buttons "
    "required along the pyjama placket at stated spacing..",
    "sleepwear-drawcord|drawcord_length_cm waist_cm|cord:positive:drawcord_length_cm,"
    "waist:positive:waist_cm|tail=(cord - waist) / 2|cord_tails_long cord_tails_short tail >= "
    "15|tail_cm=v.quantize(tail, '0.1')|Drawcord tails beyond waist circumference, per side..",
    "dance-tutu-layers|tutu_layers:i layer_length_cm|layers:positive_int:tutu_layers,"
    "length:positive:layer_length_cm|-|tutu_full tutu_light layers >= 8|"
    "total_tulle_cm=v.quantize(length * layers, '0.1')|Tutu layer count and total tulle "
    "length..",
    "dance-pointe-ribbon|pointe_ribbon_cm ankle_cm wraps:i|ribbon:positive:pointe_ribbon_cm,"
    "ankle:positive:ankle_cm,wraps:positive_int:wraps|tail=(ribbon - ankle * wraps) / 2|"
    "ribbon_tails_long ribbon_tails_short tail >= 10|tail_cm=v.quantize(tail, '0.1')|Pointe "
    "shoe ribbon tails after ankle wraps..",
    "dance-warmup-weight|warmup_weight_g body_weight_kg|garment:positive:warmup_weight_g,"
    "body:positive:body_weight_kg|share=pct(garment, body * 1000)|warmup_heavy warmup_light "
    "share > 2|share_pct=share|Warm-up garment weight share of body weight..",
    "dance-quick-change|costume_change_seconds:i allowed_seconds:i|"
    "seconds:positive_int:costume_change_seconds,allowed:positive_int:allowed_seconds|-|"
    "change_made change_missed seconds <= allowed|margin_seconds=allowed - seconds|"
    "Quick-change time against the allowed interval..",
    "dance-seam-strain|seam_strain_bp:bp limit_bp:bp|strain:integer:seam_strain_bp,"
    "limit:integer:limit_bp|-|seam_holds seam_strains strain <= limit|margin_bp=limit - strain|"
    "Costume seam strain at full extension against limit..",
)
