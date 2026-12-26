"""Printing and decoration arithmetic: ink, cure, thread and press time.

Decoration is priced per placement, not per garment in the abstract.
Screen ink scales with colours and stated waste, curing is a dwell
time the belt must actually deliver, embroidery thread comes off
cones, heat transfer is press cycle time, applique consumes fabric
area across a stated width, and discharge paste carries its
activator share. Money is integer cents; consumable quantities are
exact Decimal products of the stated rates.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

PRINTING_MODEL_CALCS = model_rows(
    "production",
    "screen-print-ink-usage|garments:i colours:i ink_grams_per_garment_colour "
    "waste_bp:bp=1000 ink_cost_cents_per_kg:i|garments:positive_int,"
    "colours:positive_int,grams:positive,waste:bp_frac,cost_per_kg:positive_int|"
    "!2:out_of_range:waste_bp must not be negative:waste_bp:waste < 0;"
    "net_grams=Decimal(garments * colours) * grams;total_grams=net_grams * (1 + waste);"
    "total_kg=total_grams / 1000|='ink_costed'|net_ink_kg~0.001=net_grams / 1000;"
    "total_ink_kg~0.001=total_kg;ink_per_garment_grams~=total_grams / garments;"
    "ink_cost_cents=ceil(total_kg * cost_per_kg);cost_per_garment_cents~=total_kg * "
    "cost_per_kg / garments|Screen-print ink by colour count, with make-ready waste "
    "stated.",
    "print-placement-capacity|pieces:i placements_per_piece:i seconds_per_placement "
    "operators:i shift_minutes:i=480 efficiency_bp:bp=8000|pieces:positive_int,"
    "placements_each:positive_int,seconds:positive,operators:positive_int,"
    "shift:positive_int,efficiency:bp_frac|!2:out_of_range:efficiency_bp must be "
    "inside 1..10000:efficiency_bp:efficiency <= 0 or efficiency > 1;placements=pieces "
    "* placements_each;needed_minutes=Decimal(placements) * seconds / 60;"
    "capacity_minutes=Decimal(operators * shift) * efficiency;"
    "per_operator=Decimal(shift) * efficiency|capacity_sufficient capacity_shortfall "
    "needed_minutes <= capacity_minutes|total_placements=placements;"
    "operator_minutes_needed~0.1=needed_minutes;capacity_minutes~0.1;"
    "operators_needed=ceil(needed_minutes / per_operator);"
    "shifts_needed~=needed_minutes / capacity_minutes;"
    "utilisation_pct=pct(needed_minutes, capacity_minutes)|Placement capacity: "
    "operator-minutes against shift capacity.",
    "embroidery-thread-usage|stitches_per_piece:i pieces:i "
    "thread_metres_per_1000_stitches waste_bp:bp=800 cone_metres:i=5000|"
    "stitches:positive_int,pieces:positive_int,metres_per_1000:positive,waste:bp_frac,"
    "cone:positive_int|!2:out_of_range:waste_bp must not be negative:waste_bp:waste < "
    "0;net=Decimal(stitches * pieces) / 1000 * metres_per_1000;total=net * (1 + waste)|"
    "='thread_costed'|net_thread_metres~0.1=net;total_thread_metres~0.1=total;"
    "thread_per_piece_metres~=total / pieces;cones_needed=ceil(total / cone);"
    "total_stitches=stitches * pieces|Embroidery thread metres and cones from stitch "
    "count.",
    "heat-transfer-press-plan|pieces:i press_seconds load_unload_seconds presses:i "
    "shift_minutes:i=480 efficiency_bp:bp=8500|pieces:positive_int,"
    "press_seconds:positive,handling:decimal,presses:positive_int,shift:positive_int,"
    "efficiency:bp_frac|!2:out_of_range:handling not negative, efficiency_bp inside "
    "1..10000::handling < 0 or efficiency <= 0 or efficiency > 1;cycle=press_seconds + "
    "handling;capacity_each=Decimal(shift * 60) * efficiency / cycle;"
    "capacity=capacity_each * presses|capacity_sufficient capacity_shortfall "
    "Decimal(pieces) <= capacity|cycle_seconds~0.1=cycle;"
    "handling_share_pct=pct(handling, cycle);"
    "capacity_per_press_shift~0.1=capacity_each;total_capacity_shift~0.1=capacity;"
    "presses_needed=ceil(Decimal(pieces) / capacity_each);"
    "utilisation_pct=pct(Decimal(pieces), capacity)|Heat-transfer press capacity from "
    "full cycle time.",
    "applique-fabric-usage|pieces:i applique_area_cm2 fabric_width_cm waste_bp:bp=1200 "
    "fabric_cost_cents_per_m:i|pieces:positive_int,area_cm2:positive,width_cm:positive,"
    "waste:bp_frac,cost_per_m:positive_int|!2:out_of_range:waste_bp must not be "
    "negative:waste_bp:waste < 0;total_area_m2=Decimal(pieces) * area_cm2 / 10000 * (1 "
    "+ waste);metres=total_area_m2 / (width_cm / 100)|='applique_costed'|"
    "total_area_m2~;fabric_metres~=metres;metres_per_piece~0.0001=metres / pieces;"
    "fabric_cost_cents=ceil(metres * cost_per_m)|Applique fabric metres from piece "
    "area across fabric width.",
    "discharge-print-chemical|garments:i print_area_m2_per_garment paste_grams_per_m2 "
    "activator_bp:bp=600 paste_cost_cents_per_kg:i|garments:positive_int,area:positive,"
    "grams_per_m2:positive,activator:bp_frac,cost_per_kg:positive_int|"
    "!2:out_of_range:activator_bp must be inside 1..9999:activator_bp:activator <= 0 "
    "or activator >= 1;paste_grams=Decimal(garments) * area * grams_per_m2;"
    "paste_kg=paste_grams / 1000|='discharge_costed'|"
    "total_print_area_m2~=Decimal(garments) * area;paste_kg~0.001;"
    "activator_grams~0.1=paste_grams * activator;paste_per_garment_grams~=paste_grams "
    "/ garments;paste_cost_cents=ceil(paste_kg * cost_per_kg)|Discharge paste and "
    "activator from printed area per garment.",
    "curing-tunnel-throughput|belt_length_m belt_speed_m_per_min pieces_per_metre "
    "cure_seconds_required|length:positive,speed:positive,pieces_per_metre:positive,"
    "required:positive|dwell_seconds=length / speed * 60;max_speed=length * 60 / "
    "required|cure_sufficient under_cured dwell_seconds >= required|dwell_seconds~0.1;"
    "cure_seconds_required~0.1=required;dwell_margin_seconds~0.1=dwell_seconds - "
    "required;throughput_pieces_per_hour~0.1=pieces_per_metre * speed * 60;"
    "max_belt_speed_m_per_min~=max_speed;"
    "max_throughput_pieces_per_hour~0.1=pieces_per_metre * max_speed * 60|Curing dwell "
    "the belt delivers against the dwell ink requires.~Throughput is pieces per metre "
    "times belt speed, dwell is belt length over speed. Speeding the belt raises "
    "output and cuts cure in the same motion, so an under-cured verdict names the "
    "trade instead of letting wash-fastness find it later.",
)

DTG_PRINTING_MODELS_CALCS = model_rows(
    "production",
    "dtg-ink-coverage|print_area_cm2 ink_ml|area:positive,ink:positive|per_100=ink / "
    "area * 100|dtg_ink_heavy dtg_ink_lean per_100 > 4|ink_ml_per_100cm2~0.001=per_100;"
    "ink_ml~0.001=ink|Ink volume per print area for DTG coverage planning..",
    "dtg-pretreat-dose|pretreat_ml garment_area_m2|pretreat:positive,area:positive|"
    "dose=pretreat / area|pretreat_wet pretreat_dry dose > 60|"
    "pretreat_ml_per_m2~0.1=dose;pretreat_ml~0.1=pretreat|Pretreatment dose per square "
    "metre of garment surface..",
    "dtg-white-underbase|underbase_ml colour_ink_ml|underbase:positive,colour:positive|"
    "total=underbase + colour;share=underbase / total * 100|underbase_heavy "
    "underbase_balanced share > 60|total_ink_ml~0.001=total;underbase_share_pct~=share|"
    "White underbase share of total DTG ink laid down..",
    "dtg-cure-energy|cure_seconds heater_kw garments:i|seconds:positive,power:positive,"
    "garments:positive_int|kwh_each=power * seconds / 3600;batch=kwh_each * garments|"
    "cure_energy_high cure_energy_standard kwh_each > Decimal('0.05')|"
    "kwh_per_garment~0.001=kwh_each;batch_kwh~=batch|Cure tunnel energy per garment at "
    "stated heater power..",
    "dtg-print-speed|print_height_cm carriage_cm_per_second passes:i|height:positive,"
    "speed:positive,passes:positive_int|seconds=height / speed * passes|dtg_slow_print "
    "dtg_fast_print seconds > 90|print_seconds~0.1=seconds;"
    "prints_per_hour~0.1=Decimal(3600) / seconds|Print time from height, carriage "
    "speed and pass count..",
    "dtg-nozzle-health|total_nozzles:i blocked_nozzles:i|total:positive_int,"
    "blocked:nonnegative_int|share=Decimal(blocked) / total * 100|head_clean_needed "
    "head_healthy share > 2|blocked_share_pct~=share;working_nozzles=total - blocked|"
    "Blocked nozzle share for printhead maintenance calls..",
    "dtg-ink-cost|ink_ml ink_cents_per_litre|ink:positive,rate:positive|cost=ink / "
    "1000 * rate|dtg_cost_high dtg_cost_standard cost > 150|ink_cost_cents~1=cost;"
    "ink_ml~0.001=ink|Ink cost per print from volume and litre price..",
    "dtg-resolution-dot|dpi:i dot_volume_pl|dpi:positive_int,volume:positive|"
    "pitch_um=Decimal(25400) / dpi|dtg_fine_detail dtg_coarse_detail dpi >= 1200|"
    "dot_pitch_um~0.1=pitch_um;dot_volume_pl~0.1=volume|Dot pitch from print "
    "resolution for artwork checks..",
    "dtg-garment-loading|load_seconds print_seconds unload_seconds|load:positive,"
    "print_s:positive,unload:positive|cycle=load + print_s + unload;share=load / cycle "
    "* 100|loading_bottleneck loading_balanced share > 25|cycle_seconds~0.1=cycle;"
    "loading_share_pct~=share|Operator cycle share spent loading against printing..",
    "dtg-wash-fastness|initial_density washed_density washes:i|initial:positive,"
    "washed:positive,washes:positive_int|retained=washed / initial * 100;per_wash=(100 "
    "- retained) / washes|dtg_fade_fast dtg_fade_slow per_wash > 1|"
    "retained_density_pct~=retained;loss_per_wash_pct~0.001=per_wash|Print density "
    "retained per wash cycle average..",
    "dtg-platen-size|print_width_cm platen_width_cm print_height_cm platen_height_cm|"
    "pw:positive,plw:positive,ph:positive,plh:positive|print_area=pw * ph;"
    "share=print_area / (plw * plh) * 100|platen_full platen_roomy share > 85|"
    "print_area_cm2~0.1=print_area;platen_share_pct~=share|Print area share of platen "
    "area for placement planning..",
    "dtg-humidity-window|room_humidity_bp:bp target_bp:bp|room:bp_frac,target:bp_frac|"
    "deviation=(room - target) * 100|humidity_outside humidity_inside abs(deviation) > "
    "10|deviation_points~=deviation;room_humidity_pct~=room * 100|Room humidity "
    "deviation from the DTG target window..",
    "dtg-ink-waste-flush|flush_ml prints:i ink_used_ml|flush:positive,"
    "prints:positive_int,used:positive|share=flush / used * 100;per_print=flush / "
    "prints|flush_wasteful flush_lean share > 8|flush_share_pct~=share;"
    "flush_ml_per_print~0.001=per_print|Flush waste share of ink used across a print "
    "run..",
    "dtg-colour-gamut|covered_colours:i palette_colours:i|covered:positive_int,"
    "palette:positive_int|share=Decimal(covered) / palette * 100|gamut_wide "
    "gamut_narrow share >= 90|gamut_coverage_pct~=share;outside_colours=palette - "
    "covered|Palette colours inside the DTG gamut share..",
    "dtg-pretreat-dry-time|wet_ml evaporation_ml_per_minute|wet:positive,rate:positive|"
    "minutes=wet / rate|pretreat_slow_dry pretreat_quick_dry minutes > 5|"
    "dry_minutes~0.1=minutes;wet_ml~0.1=wet|Pretreatment drying minutes at stated "
    "evaporation rate..",
    "dtg-batch-throughput|printers:i prints_per_hour:i shift_hours|"
    "printers:positive_int,rate:positive_int,shift:positive|output=printers * rate * "
    "shift|dtg_capacity_high dtg_capacity_low output > 1000|prints_per_shift~1=output;"
    "prints_per_printer~1=rate * shift|Batch output per shift across the DTG printer "
    "fleet..",
)

SUBLIMATION_MODELS_CALCS = model_rows(
    "production",
    "sublimation-transfer-yield|paper_area_m2 garment_area_m2|paper:positive,"
    "garment:positive|yield_share=garment / paper * 100|paper_efficient paper_wasteful "
    "yield_share >= 80|paper_yield_pct~=yield_share;waste_area_m2~0.001=paper - "
    "garment|Transfer paper utilisation against garment print area..",
    "sublimation-press-energy|press_kw press_seconds garments:i|power:positive,"
    "seconds:positive,garments:positive_int|kwh_each=power * seconds / 3600;"
    "batch=kwh_each * garments|press_energy_high press_energy_standard kwh_each > "
    "Decimal('0.03')|kwh_per_garment~0.001=kwh_each;batch_kwh~=batch|Heat press energy "
    "per garment at stated dwell..",
    "sublimation-ink-load|ink_g_per_m2 print_area_m2|load:positive,area:positive|"
    "grams=load * area|ink_load_heavy ink_load_light load > 12|ink_grams~0.001=grams;"
    "ink_g_per_m2~0.1=load|Sublimation ink grams laid on the transfer sheet..",
    "sublimation-colour-shift|target_density achieved_density|target:positive,"
    "achieved:positive|share=achieved / target * 100|colour_on_target colour_pale "
    "share >= 95|density_share_pct~=share;density_gap~0.001=achieved - target|Colour "
    "density achieved against the sublimation target..",
    "sublimation-polyester-share|polyester_bp:bp minimum_bp:bp|polyester:bp_frac,"
    "minimum:bp_frac|margin=(polyester - minimum) * 100|polyester_suitable "
    "polyester_risky margin >= 0|polyester_margin_points~=margin;"
    "polyester_pct~=polyester * 100|Polyester content margin over the sublimation "
    "minimum..",
    "sublimation-ghosting-risk|paper_shift_mm print_width_cm|shift:positive,"
    "width:positive|share=shift / (width * 10) * 100|ghosting_likely ghosting_unlikely "
    "shift > 1|shift_share_pct~0.001=share;shift_mm~0.1=shift|Paper shift share of "
    "print width for ghosting risk..",
    "sublimation-press-pressure|force_n platen_area_m2|force:positive,area:positive|"
    "kpa=force / area / 1000|pressure_firm pressure_light kpa > 35|"
    "pressure_kpa~0.1=kpa;force_n~0.1=force|Press pressure from force over platen "
    "area..",
    "sublimation-dwell-window|dwell_seconds fabric_thickness_mm|dwell:positive,"
    "thickness:positive|per_mm=dwell / thickness|dwell_long dwell_short per_mm > 60|"
    "seconds_per_mm~0.1=per_mm;dwell_seconds~0.1=dwell|Dwell seconds per millimetre of "
    "fabric thickness..",
    "sublimation-paper-cost|paper_cents_per_m2 area_m2 garments:i|rate:positive,"
    "area:positive,garments:positive_int|each=rate * area;batch=each * garments|"
    "paper_cost_high paper_cost_standard each > 120|paper_cents_per_garment~1=each;"
    "batch_paper_cents~1=batch|Transfer paper cost per garment and batch..",
    "sublimation-shrink-press|before_cm after_cm|before:positive,after:positive|"
    "shrink=(before - after) / before * 100|press_shrink_high press_shrink_low shrink "
    "> 3|press_shrink_pct~=shrink;length_lost_cm~0.1=before - after|Fabric shrinkage "
    "share through the sublimation press..",
    "sublimation-registration|offset_mm tolerance_mm|offset:positive,"
    "tolerance:positive|margin=tolerance - offset;share=offset / tolerance * 100|"
    "registration_fail registration_pass margin < 0|offset_margin_mm~0.001=margin;"
    "tolerance_used_pct~=share|Registration offset margin against stated tolerance..",
    "sublimation-batch-rate|presses:i cycle_seconds shift_hours|presses:positive_int,"
    "cycle:positive,shift:positive|per_press=shift * 3600 / cycle;total=per_press * "
    "presses|sublimation_capacity_high sublimation_capacity_low total > 1500|"
    "garments_per_shift~1=total;garments_per_press~1=per_press|Sublimation output per "
    "shift across heat presses..",
    "sublimation-ink-penetration|penetration_um fibre_diameter_um|penetration:positive,"
    "fibre:positive|ratio=penetration / fibre|penetration_deep penetration_surface "
    "ratio > 2|penetration_ratio~0.001=ratio;penetration_um~0.1=penetration|Ink "
    "penetration depth against fibre diameter..",
    "sublimation-wash-retention|initial_density washed_density|initial:positive,"
    "washed:positive|retained=washed / initial * 100|sublimation_fast "
    "sublimation_fading retained >= 92|retained_density_pct~=retained;"
    "density_loss~0.001=initial - washed|Sublimation density retained after washing..",
    "sublimation-edge-bleed|bleed_mm line_width_mm|bleed:positive,line:positive|"
    "share=bleed / line * 100|bleed_visible bleed_sharp share > 15|"
    "bleed_share_pct~=share;bleed_mm~0.001=bleed|Edge bleed share of printed line "
    "width..",
    "sublimation-temperature-margin|press_temp_c scorch_temp_c|press:positive,"
    "scorch:positive|margin=scorch - press|scorch_risk scorch_safe margin < 15|"
    "temperature_margin_c~0.1=margin;press_temp_c~0.1=press|Press temperature margin "
    "below fabric scorch point..",
)
