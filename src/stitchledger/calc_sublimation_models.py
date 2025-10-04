"""Sublimation transfer arithmetic: paper, press and colour.

Sublimation quality is transfer yield, dwell and density;
each calculator states its process model.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("production")


C.models(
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

SUBLIMATION_MODELS_CALCS: tuple[Calc, ...] = C.calcs
