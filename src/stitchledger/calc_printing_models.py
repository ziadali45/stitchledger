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

PRINTING_MODEL_CALCS = model_rows("production",
    "screen-print-ink-usage|"
    "garments:i colours:i ink_grams_per_garment_colour waste_bp:bp=1000 ink_cost_cents_per_kg:i|"
    "garments:positive_int:garments,colours:positive_int:colours,"
    "grams:positive:ink_grams_per_garment_colour,waste:bp_frac:waste_bp,"
    "cost_per_kg:positive_int:ink_cost_cents_per_kg|"
    "!2:out_of_range:waste_bp must not be negative:waste_bp:waste < 0;"
    "net_grams=Decimal(garments * colours) * grams;total_grams=net_grams * (1 + waste);"
    "total_kg=total_grams / 1000|='ink_costed'|"
    "net_ink_kg=v.quantize(net_grams / 1000, '0.001');"
    "total_ink_kg=v.quantize(total_kg, '0.001');"
    "ink_per_garment_grams=v.quantize(total_grams / garments);"
    "ink_cost_cents=ceil(total_kg * cost_per_kg);"
    "cost_per_garment_cents=v.quantize(total_kg * cost_per_kg / garments)|"
    "Screen-print ink by colour count, with make-ready waste stated.",
    "print-placement-capacity|"
    "pieces:i placements_per_piece:i seconds_per_placement operators:i shift_minutes:i=480 "
    "efficiency_bp:bp=8000|"
    "pieces:positive_int:pieces,placements_each:positive_int:placements_per_piece,"
    "seconds:positive:seconds_per_placement,operators:positive_int:operators,"
    "shift:positive_int:shift_minutes,efficiency:bp_frac:efficiency_bp|"
    "!2:out_of_range:efficiency_bp must be inside 1..10000:efficiency_bp:efficiency <= 0 or "
    "efficiency > 1;"
    "placements=pieces * placements_each;needed_minutes=Decimal(placements) * seconds / 60;"
    "capacity_minutes=Decimal(operators * shift) * efficiency;"
    "per_operator=Decimal(shift) * efficiency|"
    "capacity_sufficient capacity_shortfall needed_minutes <= capacity_minutes|"
    "total_placements=placements;operator_minutes_needed=v.quantize(needed_minutes, '0.1');"
    "capacity_minutes=v.quantize(capacity_minutes, '0.1');"
    "operators_needed=ceil(needed_minutes / per_operator);"
    "shifts_needed=v.quantize(needed_minutes / capacity_minutes);"
    "utilisation_pct=pct(needed_minutes, capacity_minutes)|"
    "Placement capacity: operator-minutes against shift capacity.",
    "embroidery-thread-usage|"
    "stitches_per_piece:i pieces:i thread_metres_per_1000_stitches waste_bp:bp=800 "
    "cone_metres:i=5000|"
    "stitches:positive_int:stitches_per_piece,pieces:positive_int:pieces,"
    "metres_per_1000:positive:thread_metres_per_1000_stitches,waste:bp_frac:waste_bp,"
    "cone:positive_int:cone_metres|"
    "!2:out_of_range:waste_bp must not be negative:waste_bp:waste < 0;"
    "net=Decimal(stitches * pieces) / 1000 * metres_per_1000;total=net * (1 + waste)|"
    "='thread_costed'|net_thread_metres=v.quantize(net, '0.1');"
    "total_thread_metres=v.quantize(total, '0.1');"
    "thread_per_piece_metres=v.quantize(total / pieces);cones_needed=ceil(total / cone);"
    "total_stitches=stitches * pieces|Embroidery thread metres and cones from stitch count.",
    "heat-transfer-press-plan|"
    "pieces:i press_seconds load_unload_seconds presses:i shift_minutes:i=480 "
    "efficiency_bp:bp=8500|"
    "pieces:positive_int:pieces,press_seconds:positive:press_seconds,"
    "handling:decimal:load_unload_seconds,presses:positive_int:presses,"
    "shift:positive_int:shift_minutes,efficiency:bp_frac:efficiency_bp|"
    "!2:out_of_range:handling not negative, efficiency_bp inside 1..10000::handling < 0 or "
    "efficiency <= 0 or efficiency > 1;"
    "cycle=press_seconds + handling;capacity_each=Decimal(shift * 60) * efficiency / cycle;"
    "capacity=capacity_each * presses|"
    "capacity_sufficient capacity_shortfall Decimal(pieces) <= capacity|"
    "cycle_seconds=v.quantize(cycle, '0.1');handling_share_pct=pct(handling, cycle);"
    "capacity_per_press_shift=v.quantize(capacity_each, '0.1');"
    "total_capacity_shift=v.quantize(capacity, '0.1');"
    "presses_needed=ceil(Decimal(pieces) / capacity_each);"
    "utilisation_pct=pct(Decimal(pieces), capacity)|"
    "Heat-transfer press capacity from full cycle time.",
    "applique-fabric-usage|"
    "pieces:i applique_area_cm2 fabric_width_cm waste_bp:bp=1200 fabric_cost_cents_per_m:i|"
    "pieces:positive_int:pieces,area_cm2:positive:applique_area_cm2,"
    "width_cm:positive:fabric_width_cm,waste:bp_frac:waste_bp,"
    "cost_per_m:positive_int:fabric_cost_cents_per_m|"
    "!2:out_of_range:waste_bp must not be negative:waste_bp:waste < 0;"
    "total_area_m2=Decimal(pieces) * area_cm2 / 10000 * (1 + waste);"
    "metres=total_area_m2 / (width_cm / 100)|='applique_costed'|"
    "total_area_m2=v.quantize(total_area_m2);fabric_metres=v.quantize(metres);"
    "metres_per_piece=v.quantize(metres / pieces, '0.0001');"
    "fabric_cost_cents=ceil(metres * cost_per_m)|"
    "Applique fabric metres from piece area across fabric width.",
    "discharge-print-chemical|"
    "garments:i print_area_m2_per_garment paste_grams_per_m2 activator_bp:bp=600 "
    "paste_cost_cents_per_kg:i|"
    "garments:positive_int:garments,area:positive:print_area_m2_per_garment,"
    "grams_per_m2:positive:paste_grams_per_m2,activator:bp_frac:activator_bp,"
    "cost_per_kg:positive_int:paste_cost_cents_per_kg|"
    "!2:out_of_range:activator_bp must be inside 1..9999:activator_bp:activator <= 0 or "
    "activator >= 1;"
    "paste_grams=Decimal(garments) * area * grams_per_m2;paste_kg=paste_grams / 1000|"
    "='discharge_costed'|total_print_area_m2=v.quantize(Decimal(garments) * area);"
    "paste_kg=v.quantize(paste_kg, '0.001');"
    "activator_grams=v.quantize(paste_grams * activator, '0.1');"
    "paste_per_garment_grams=v.quantize(paste_grams / garments);"
    "paste_cost_cents=ceil(paste_kg * cost_per_kg)|"
    "Discharge paste and activator from printed area per garment.",
    "curing-tunnel-throughput|belt_length_m belt_speed_m_per_min pieces_per_metre "
    "cure_seconds_required|length:positive:belt_length_m,speed:positive:belt_speed_m_per_min,"
    "pieces_per_metre:positive:pieces_per_metre,required:positive:cure_seconds_required|"
    "dwell_seconds=length / speed * 60;max_speed=length * 60 / required|cure_sufficient "
    "under_cured dwell_seconds >= required|dwell_seconds=v.quantize(dwell_seconds, '0.1');"
    "cure_seconds_required=v.quantize(required, '0.1');"
    "dwell_margin_seconds=v.quantize(dwell_seconds - required, '0.1');"
    "throughput_pieces_per_hour=v.quantize(pieces_per_metre * speed * 60, '0.1');"
    "max_belt_speed_m_per_min=v.quantize(max_speed);"
    "max_throughput_pieces_per_hour=v.quantize(pieces_per_metre * max_speed * 60, '0.1')|"
    "Curing dwell the belt delivers against the dwell ink requires.~Throughput is pieces per "
    "metre times belt speed, dwell is belt length over speed. Speeding the belt raises output "
    "and cuts cure in the same motion, so an under-cured verdict names the trade instead of "
    "letting wash-fastness find it later."
)

DTG_PRINTING_MODELS_CALCS = model_rows("production",
    "dtg-ink-coverage|print_area_cm2 ink_ml|area:positive:print_area_cm2,ink:positive:ink_ml|"
    "per_100=ink / area * 100|dtg_ink_heavy dtg_ink_lean per_100 > 4|"
    "ink_ml_per_100cm2=v.quantize(per_100, '0.001');ink_ml=v.quantize(ink, '0.001')|Ink volume "
    "per print area for DTG coverage planning..",
    "dtg-pretreat-dose|pretreat_ml garment_area_m2|pretreat:positive:pretreat_ml,"
    "area:positive:garment_area_m2|dose=pretreat / area|pretreat_wet pretreat_dry dose > 60|"
    "pretreat_ml_per_m2=v.quantize(dose, '0.1');pretreat_ml=v.quantize(pretreat, '0.1')|"
    "Pretreatment dose per square metre of garment surface..",
    "dtg-white-underbase|underbase_ml colour_ink_ml|underbase:positive:underbase_ml,"
    "colour:positive:colour_ink_ml|total=underbase + colour;share=underbase / total * 100|"
    "underbase_heavy underbase_balanced share > 60|total_ink_ml=v.quantize(total, '0.001');"
    "underbase_share_pct=v.quantize(share)|White underbase share of total DTG ink laid down..",
    "dtg-cure-energy|cure_seconds heater_kw garments:i|seconds:positive:cure_seconds,"
    "power:positive:heater_kw,garments:positive_int:garments|kwh_each=power * seconds / 3600;"
    "batch=kwh_each * garments|cure_energy_high cure_energy_standard kwh_each > "
    "Decimal('0.05')|kwh_per_garment=v.quantize(kwh_each, '0.001');batch_kwh=v.quantize(batch)|"
    "Cure tunnel energy per garment at stated heater power..",
    "dtg-print-speed|print_height_cm carriage_cm_per_second passes:i|"
    "height:positive:print_height_cm,speed:positive:carriage_cm_per_second,"
    "passes:positive_int:passes|seconds=height / speed * passes|dtg_slow_print dtg_fast_print "
    "seconds > 90|print_seconds=v.quantize(seconds, '0.1');"
    "prints_per_hour=v.quantize(Decimal(3600) / seconds, '0.1')|Print time from height, "
    "carriage speed and pass count..",
    "dtg-nozzle-health|total_nozzles:i blocked_nozzles:i|total:positive_int:total_nozzles,"
    "blocked:nonnegative_int:blocked_nozzles|share=Decimal(blocked) / total * 100|"
    "head_clean_needed head_healthy share > 2|blocked_share_pct=v.quantize(share);"
    "working_nozzles=total - blocked|Blocked nozzle share for printhead maintenance calls..",
    "dtg-ink-cost|ink_ml ink_cents_per_litre|ink:positive:ink_ml,"
    "rate:positive:ink_cents_per_litre|cost=ink / 1000 * rate|dtg_cost_high dtg_cost_standard "
    "cost > 150|ink_cost_cents=v.quantize(cost, '1');ink_ml=v.quantize(ink, '0.001')|Ink cost "
    "per print from volume and litre price..",
    "dtg-resolution-dot|dpi:i dot_volume_pl|dpi:positive_int:dpi,volume:positive:dot_volume_pl|"
    "pitch_um=Decimal(25400) / dpi|dtg_fine_detail dtg_coarse_detail dpi >= 1200|"
    "dot_pitch_um=v.quantize(pitch_um, '0.1');dot_volume_pl=v.quantize(volume, '0.1')|Dot "
    "pitch from print resolution for artwork checks..",
    "dtg-garment-loading|load_seconds print_seconds unload_seconds|load:positive:load_seconds,"
    "print_s:positive:print_seconds,unload:positive:unload_seconds|cycle=load + print_s + "
    "unload;share=load / cycle * 100|loading_bottleneck loading_balanced share > 25|"
    "cycle_seconds=v.quantize(cycle, '0.1');loading_share_pct=v.quantize(share)|Operator cycle "
    "share spent loading against printing..",
    "dtg-wash-fastness|initial_density washed_density washes:i|"
    "initial:positive:initial_density,washed:positive:washed_density,"
    "washes:positive_int:washes|retained=washed / initial * 100;per_wash=(100 - retained) / "
    "washes|dtg_fade_fast dtg_fade_slow per_wash > 1|retained_density_pct=v.quantize(retained);"
    "loss_per_wash_pct=v.quantize(per_wash, '0.001')|Print density retained per wash cycle "
    "average..",
    "dtg-platen-size|print_width_cm platen_width_cm print_height_cm platen_height_cm|"
    "pw:positive:print_width_cm,plw:positive:platen_width_cm,ph:positive:print_height_cm,"
    "plh:positive:platen_height_cm|print_area=pw * ph;share=print_area / (plw * plh) * 100|"
    "platen_full platen_roomy share > 85|print_area_cm2=v.quantize(print_area, '0.1');"
    "platen_share_pct=v.quantize(share)|Print area share of platen area for placement "
    "planning..",
    "dtg-humidity-window|room_humidity_bp:bp target_bp:bp|room:bp_frac:room_humidity_bp,"
    "target:bp_frac:target_bp|deviation=(room - target) * 100|humidity_outside humidity_inside "
    "abs(deviation) > 10|deviation_points=v.quantize(deviation);"
    "room_humidity_pct=v.quantize(room * 100)|Room humidity deviation from the DTG target "
    "window..",
    "dtg-ink-waste-flush|flush_ml prints:i ink_used_ml|flush:positive:flush_ml,"
    "prints:positive_int:prints,used:positive:ink_used_ml|share=flush / used * 100;"
    "per_print=flush / prints|flush_wasteful flush_lean share > 8|"
    "flush_share_pct=v.quantize(share);flush_ml_per_print=v.quantize(per_print, '0.001')|Flush "
    "waste share of ink used across a print run..",
    "dtg-colour-gamut|covered_colours:i palette_colours:i|covered:positive_int:covered_colours,"
    "palette:positive_int:palette_colours|share=Decimal(covered) / palette * 100|gamut_wide "
    "gamut_narrow share >= 90|gamut_coverage_pct=v.quantize(share);outside_colours=palette - "
    "covered|Palette colours inside the DTG gamut share..",
    "dtg-pretreat-dry-time|wet_ml evaporation_ml_per_minute|wet:positive:wet_ml,"
    "rate:positive:evaporation_ml_per_minute|minutes=wet / rate|pretreat_slow_dry "
    "pretreat_quick_dry minutes > 5|dry_minutes=v.quantize(minutes, '0.1');"
    "wet_ml=v.quantize(wet, '0.1')|Pretreatment drying minutes at stated evaporation rate..",
    "dtg-batch-throughput|printers:i prints_per_hour:i shift_hours|"
    "printers:positive_int:printers,rate:positive_int:prints_per_hour,"
    "shift:positive:shift_hours|output=printers * rate * shift|dtg_capacity_high "
    "dtg_capacity_low output > 1000|prints_per_shift=v.quantize(output, '1');"
    "prints_per_printer=v.quantize(rate * shift, '1')|Batch output per shift across the DTG "
    "printer fleet..",
)

SUBLIMATION_MODELS_CALCS = model_rows("production",
    "sublimation-transfer-yield|paper_area_m2 garment_area_m2|paper:positive:paper_area_m2,"
    "garment:positive:garment_area_m2|yield_share=garment / paper * 100|paper_efficient "
    "paper_wasteful yield_share >= 80|paper_yield_pct=v.quantize(yield_share);"
    "waste_area_m2=v.quantize(paper - garment, '0.001')|Transfer paper utilisation against "
    "garment print area..",
    "sublimation-press-energy|press_kw press_seconds garments:i|power:positive:press_kw,"
    "seconds:positive:press_seconds,garments:positive_int:garments|kwh_each=power * seconds / "
    "3600;batch=kwh_each * garments|press_energy_high press_energy_standard kwh_each > "
    "Decimal('0.03')|kwh_per_garment=v.quantize(kwh_each, '0.001');batch_kwh=v.quantize(batch)|"
    "Heat press energy per garment at stated dwell..",
    "sublimation-ink-load|ink_g_per_m2 print_area_m2|load:positive:ink_g_per_m2,"
    "area:positive:print_area_m2|grams=load * area|ink_load_heavy ink_load_light load > 12|"
    "ink_grams=v.quantize(grams, '0.001');ink_g_per_m2=v.quantize(load, '0.1')|Sublimation ink "
    "grams laid on the transfer sheet..",
    "sublimation-colour-shift|target_density achieved_density|target:positive:target_density,"
    "achieved:positive:achieved_density|share=achieved / target * 100|colour_on_target "
    "colour_pale share >= 95|density_share_pct=v.quantize(share);"
    "density_gap=v.quantize(achieved - target, '0.001')|Colour density achieved against the "
    "sublimation target..",
    "sublimation-polyester-share|polyester_bp:bp minimum_bp:bp|polyester:bp_frac:polyester_bp,"
    "minimum:bp_frac:minimum_bp|margin=(polyester - minimum) * 100|polyester_suitable "
    "polyester_risky margin >= 0|polyester_margin_points=v.quantize(margin);"
    "polyester_pct=v.quantize(polyester * 100)|Polyester content margin over the sublimation "
    "minimum..",
    "sublimation-ghosting-risk|paper_shift_mm print_width_cm|shift:positive:paper_shift_mm,"
    "width:positive:print_width_cm|share=shift / (width * 10) * 100|ghosting_likely "
    "ghosting_unlikely shift > 1|shift_share_pct=v.quantize(share, '0.001');"
    "shift_mm=v.quantize(shift, '0.1')|Paper shift share of print width for ghosting risk..",
    "sublimation-press-pressure|force_n platen_area_m2|force:positive:force_n,"
    "area:positive:platen_area_m2|kpa=force / area / 1000|pressure_firm pressure_light kpa > "
    "35|pressure_kpa=v.quantize(kpa, '0.1');force_n=v.quantize(force, '0.1')|Press pressure "
    "from force over platen area..",
    "sublimation-dwell-window|dwell_seconds fabric_thickness_mm|dwell:positive:dwell_seconds,"
    "thickness:positive:fabric_thickness_mm|per_mm=dwell / thickness|dwell_long dwell_short "
    "per_mm > 60|seconds_per_mm=v.quantize(per_mm, '0.1');dwell_seconds=v.quantize(dwell, "
    "'0.1')|Dwell seconds per millimetre of fabric thickness..",
    "sublimation-paper-cost|paper_cents_per_m2 area_m2 garments:i|"
    "rate:positive:paper_cents_per_m2,area:positive:area_m2,garments:positive_int:garments|"
    "each=rate * area;batch=each * garments|paper_cost_high paper_cost_standard each > 120|"
    "paper_cents_per_garment=v.quantize(each, '1');batch_paper_cents=v.quantize(batch, '1')|"
    "Transfer paper cost per garment and batch..",
    "sublimation-shrink-press|before_cm after_cm|before:positive:before_cm,"
    "after:positive:after_cm|shrink=(before - after) / before * 100|press_shrink_high "
    "press_shrink_low shrink > 3|press_shrink_pct=v.quantize(shrink);"
    "length_lost_cm=v.quantize(before - after, '0.1')|Fabric shrinkage share through the "
    "sublimation press..",
    "sublimation-registration|offset_mm tolerance_mm|offset:positive:offset_mm,"
    "tolerance:positive:tolerance_mm|margin=tolerance - offset;share=offset / tolerance * 100|"
    "registration_fail registration_pass margin < 0|offset_margin_mm=v.quantize(margin, "
    "'0.001');tolerance_used_pct=v.quantize(share)|Registration offset margin against stated "
    "tolerance..",
    "sublimation-batch-rate|presses:i cycle_seconds shift_hours|presses:positive_int:presses,"
    "cycle:positive:cycle_seconds,shift:positive:shift_hours|per_press=shift * 3600 / cycle;"
    "total=per_press * presses|sublimation_capacity_high sublimation_capacity_low total > 1500|"
    "garments_per_shift=v.quantize(total, '1');garments_per_press=v.quantize(per_press, '1')|"
    "Sublimation output per shift across heat presses..",
    "sublimation-ink-penetration|penetration_um fibre_diameter_um|"
    "penetration:positive:penetration_um,fibre:positive:fibre_diameter_um|ratio=penetration / "
    "fibre|penetration_deep penetration_surface ratio > 2|penetration_ratio=v.quantize(ratio, "
    "'0.001');penetration_um=v.quantize(penetration, '0.1')|Ink penetration depth against "
    "fibre diameter..",
    "sublimation-wash-retention|initial_density washed_density|"
    "initial:positive:initial_density,washed:positive:washed_density|retained=washed / initial "
    "* 100|sublimation_fast sublimation_fading retained >= 92|"
    "retained_density_pct=v.quantize(retained);density_loss=v.quantize(initial - washed, "
    "'0.001')|Sublimation density retained after washing..",
    "sublimation-edge-bleed|bleed_mm line_width_mm|bleed:positive:bleed_mm,"
    "line:positive:line_width_mm|share=bleed / line * 100|bleed_visible bleed_sharp share > 15|"
    "bleed_share_pct=v.quantize(share);bleed_mm=v.quantize(bleed, '0.001')|Edge bleed share of "
    "printed line width..",
    "sublimation-temperature-margin|press_temp_c scorch_temp_c|press:positive:press_temp_c,"
    "scorch:positive:scorch_temp_c|margin=scorch - press|scorch_risk scorch_safe margin < 15|"
    "temperature_margin_c=v.quantize(margin, '0.1');press_temp_c=v.quantize(press, '0.1')|"
    "Press temperature margin below fabric scorch point..",
)
