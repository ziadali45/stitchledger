"""Packaging material arithmetic: board, film, wrap, tissue and fill.

Carton plans count boxes; these models price what the boxes and
bags are made of. Board burst strength from grammage and plies on a
stated factor, polybag film weight from area, gauge and density,
stretch-wrap length from pallet geometry and overlap, tissue and
hangtag string consumption, label-roll yield from annulus area, and
void fill from the air a carton ships. Money is integer cents;
material quantities are exact Decimal products of stated rates.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped, model_rows

C = grouped("planning")


_PACKAGING_MATERIALS_MODELS_1 = model_rows("planning",
    "polybag-film-weight|"
    "length_cm width_cm thickness_micron pieces:i density_g_cm3=0.92 film_cost_cents_per_kg:i|"
    "length:positive:length_cm,width:positive:width_cm,thickness:positive:thickness_micron,"
    "pieces:positive_int:pieces,density:positive:density_g_cm3,"
    "cost_per_kg:positive_int:film_cost_cents_per_kg|"
    "area_m2=length * width / 10000;grams_each=2 * area_m2 * thickness * density;"
    "total_kg=grams_each * pieces / 1000|='film_costed'|"
    "bag_area_m2=v.quantize(area_m2, '0.0001');grams_per_bag=v.quantize(grams_each);"
    "total_film_kg=v.quantize(total_kg, '0.001');"
    "film_cost_cents=ceil(total_kg * cost_per_kg);"
    "cost_per_bag_cents=v.quantize(total_kg * cost_per_kg / pieces)|"
    "Polybag film weight from bag area, gauge and polymer density.",
    "stretch-wrap-usage|"
    "pallet_length_m pallet_width_m pallet_height_m film_width_m overlap_bp:bp=5000 "
    "thickness_micron=20 density_g_cm3=0.92|"
    "length:positive:pallet_length_m,width:positive:pallet_width_m,"
    "height:positive:pallet_height_m,film_width:positive:film_width_m,"
    "overlap:bp_frac:overlap_bp,thickness:positive:thickness_micron,"
    "density:positive:density_g_cm3|"
    "!2:out_of_range:overlap_bp must be inside 0..9999:overlap_bp:overlap < 0 or overlap >= 1;"
    "effective_width=film_width * (1 - overlap);passes=ceil(height / effective_width);"
    "perimeter=2 * (length + width);film_length=Decimal(passes) * perimeter;"
    "film_area=film_length * film_width;weight_kg=film_area * thickness * density / 1000|"
    "='wrap_costed'|passes_needed=passes;"
    "effective_coverage_m=v.quantize(effective_width, '0.001');"
    "film_length_m=v.quantize(film_length);film_area_m2=v.quantize(film_area);"
    "film_weight_kg=v.quantize(weight_kg, '0.001')|"
    "Stretch-wrap length and weight to wrap a pallet load.",
    "tissue-paper-usage|"
    "garments:i sheets_per_garment:i sheet_length_cm sheet_width_cm tissue_gsm "
    "tissue_cost_cents_per_kg:i|"
    "garments:positive_int:garments,sheets:positive_int:sheets_per_garment,"
    "length:positive:sheet_length_cm,width:positive:sheet_width_cm,gsm:positive:tissue_gsm,"
    "cost_per_kg:positive_int:tissue_cost_cents_per_kg|"
    "sheet_area=length * width / 10000;total_area=Decimal(garments * sheets) * sheet_area;"
    "total_kg=total_area * gsm / 1000|='tissue_costed'|total_sheets=garments * sheets;"
    "total_area_m2=v.quantize(total_area);total_tissue_kg=v.quantize(total_kg, '0.001');"
    "grams_per_garment=v.quantize(total_kg * 1000 / garments);"
    "tissue_cost_cents=ceil(total_kg * cost_per_kg)|"
    "Tissue paper area, weight and cost per garment programme.",
    "hangtag-string-length|"
    "tags:i loop_cm knot_allowance_cm waste_bp:bp=500 string_cost_cents_per_metre|"
    "tags:positive_int:tags,loop:positive:loop_cm,knot:decimal:knot_allowance_cm,"
    "waste:bp_frac:waste_bp,cost_per_metre:positive:string_cost_cents_per_metre|"
    "!2:out_of_range:knot allowance and waste must not be negative::knot < 0 or waste < 0;"
    "cut_cm=loop + knot;metres=Decimal(tags) * cut_cm / 100 * (1 + waste)|='string_costed'|"
    "cut_length_cm=v.quantize(cut_cm, '0.1');total_string_metres=v.quantize(metres, '0.1');"
    "string_cost_cents=ceil(metres * cost_per_metre);"
    "cost_per_tag_cents=v.quantize(metres * cost_per_metre / tags)|"
    "Hangtag string metres from loop length, knot allowance, waste.",
    "label-roll-yield|"
    "labels:i label_pitch_mm core_diameter_mm outer_diameter_mm film_thickness_micron=60|"
    "labels:positive_int:labels,pitch:positive:label_pitch_mm,core:positive:core_diameter_mm,"
    "outer:positive:outer_diameter_mm,thickness:positive:film_thickness_micron|"
    "!2:out_of_range:outer_diameter_mm must exceed core_diameter_mm::outer <= core;"
    "annulus_mm2=PI * ((outer / 2) ** 2 - (core / 2) ** 2);"
    "film_length_mm=annulus_mm2 / (thickness / 1000);per_roll=int(film_length_mm / pitch);"
    "!2:out_of_range:roll geometry yields no whole labels::per_roll <= 0|"
    "='roll_yield_planned'|film_length_metres=v.quantize(film_length_mm / 1000, '0.1');"
    "labels_per_roll=per_roll;rolls_needed=ceil(Decimal(labels) / per_roll);"
    "leftover_labels=ceil(Decimal(labels) / per_roll) * per_roll - labels|"
    "Labels per roll from annulus area, pitch and film thickness.",
    "carton-board-burst-strength|board_gsm plies:i burst_factor=0.012 required_burst_kpa=800|"
    "gsm:positive:board_gsm,plies:positive_int:plies,factor:positive:burst_factor,"
    "required:positive:required_burst_kpa|total_gsm=gsm * plies;burst=total_gsm * factor * 100|"
    "burst_adequate burst_shortfall burst >= required|total_board_gsm=v.quantize(total_gsm, "
    "'0.1');estimated_burst_kpa=v.quantize(burst, '0.1');"
    "required_burst_kpa=v.quantize(required, '0.1');margin_pct=pct(burst - required, required);"
    "gsm_needed_per_ply=v.quantize(required / (factor * 100 * plies), '0.1')|Estimated board "
    "burst strength from grammage, plies and factor.~Burst strength scales with total board "
    "grammage on a stated factor (kPa per gsm for the board grade in use), so a heavier board "
    "or an extra ply is priced against the buyer's required burst figure before cartons are "
    "ordered, not after a transit failure. The factor is a parameter because grades differ.",
    "carton-void-fill|carton_cbm garment_cbm_per_piece pieces:i fill_density_kg_m3=12|"
    "carton:positive:carton_cbm,garment:positive:garment_cbm_per_piece,"
    "pieces:positive_int:pieces,density:positive:fill_density_kg_m3|garment_volume=garment * "
    "pieces;!2:out_of_range:garment volume exceeds carton volume, pieces do not "
    "fit::garment_volume > carton;void=carton - garment_volume|='well_filled' if "
    "garment_volume / carton >= Decimal('0.85') else 'void_heavy' if garment_volume / carton < "
    "Decimal('0.6') else 'fill_acceptable'|garment_volume_cbm=v.quantize(garment_volume, "
    "'0.001');void_cbm=v.quantize(void, '0.001');utilisation_pct=pct(garment_volume, carton);"
    "fill_weight_kg=v.quantize(void * density, '0.001');pieces_at_full_carton=int(carton / "
    "garment)|Void volume and fill weight inside a packed carton.~A carton ships its whole "
    "cube whether garments fill it or air does. Void is carton volume less garment volume, "
    "fill weight follows stated fill density, and utilisation states whether the answer is "
    "fill, a smaller carton, or more pieces per carton."
)

PACKAGING_MATERIAL_CALCS: tuple[Calc, ...] = C.calcs + _PACKAGING_MATERIALS_MODELS_1
