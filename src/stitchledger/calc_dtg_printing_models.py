"""Direct-to-garment printing arithmetic: ink, pretreat and cure.

DTG cost hides in ink, pretreatment and cure energy;
each calculator states its consumption model.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("production")


C.models(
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

DTG_PRINTING_MODELS_CALCS: tuple[Calc, ...] = C.calcs
