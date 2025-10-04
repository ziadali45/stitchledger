"""Lingerie construction arithmetic: wire, band, strap and cup.

Support garments are sized by load paths and elastic
moduli; each calculator states its fit model.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("production")


C.models(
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

LINGERIE_MODELS_CALCS: tuple[Calc, ...] = C.calcs
