"""Sewing speed, lay cost and roll-yield arithmetic split from cutting calculators."""

from __future__ import annotations

from stitchledger.engine import Calc, grouped, model_rows

C = grouped("production")


_SEWING_MODELS_1 = model_rows("production",
    "marker-length|"
    "consumption_m_per_garment garments_per_lay:i marker_efficiency_bp:bp end_loss_m=0.1|"
    "consumption:positive:consumption_m_per_garment,"
    "garments_per_lay:positive_int:garments_per_lay,"
    "efficiency_bp:bp_frac:marker_efficiency_bp,end_loss_m:decimal:end_loss_m|"
    "!2:out_of_range:efficiency within 1..10000bp, end loss >= 0::not 0 < efficiency_bp <= 1 "
    "or end_loss_m < 0;"
    "net=consumption * garments_per_lay;marker=net / efficiency_bp|='planned'|"
    "net_fabric_m=v.quantize(net, '0.01');marker_length_m=v.quantize(marker, '0.01');"
    "total_with_end_loss_m=v.quantize(marker + end_loss_m, '0.01');"
    "end_loss_pct=pct(end_loss_m, marker + end_loss_m)|"
    "Marker length from garment consumption and fabric width.",
    "bundle-ticket-count|colour_size_cells:i pieces_per_cell:i bundle_size:i|"
    "cells:positive_int:colour_size_cells,pieces_per_cell:positive_int:pieces_per_cell,"
    "bundle_size:positive_int:bundle_size|"
    "per_cell=ceil(Decimal(pieces_per_cell) / bundle_size);tickets=per_cell * cells;"
    "naive=ceil(Decimal(cells * pieces_per_cell) / bundle_size)|='planned'|"
    "tickets_per_cell=per_cell;total_tickets=tickets;naive_tickets=naive;"
    "extra_tickets_from_cells=tickets - naive|"
    "Bundle tickets needed for a colour/size matrix at a bundle size.",
    "fabric-roll-yield|roll_length_m defect_bp:bp remnant_m=0 consumption_m_per_garment|"
    "roll_m:positive:roll_length_m,defect_bp:bp_frac:defect_bp,remnant_m:decimal:remnant_m,"
    "consumption:positive:consumption_m_per_garment|"
    "!2:out_of_range:remnant must be below roll length::remnant_m < 0 or remnant_m >= roll_m;"
    "usable=roll_m * (1 - defect_bp) - remnant_m;"
    "!2:out_of_range:defects and remnant consume the roll::usable <= 0|='yielded'|"
    "usable_m=v.quantize(usable, '0.01');garments=floor(usable / consumption);"
    "yield_pct=pct(usable, roll_m)|"
    "Garments yielded by one fabric roll after defects and remnants.",
    "operator-rotation|shift_minutes:i max_stretch_minutes:i handover_minutes=2 operators:i|"
    "shift_minutes:positive_int:shift_minutes,max_stretch:positive_int:max_stretch_minutes,"
    "handover:decimal:handover_minutes,operator_rotation_operators:positive_int:operators|"
    "!2:out_of_range:stretch must fit the shift, handover >= 0::handover < 0 or max_stretch "
    "> shift_minutes;"
    "rotations=ceil(Decimal(shift_minutes) / max_stretch);"
    "stretch=Decimal(shift_minutes) / rotations;"
    "lost=Decimal(rotations - 1) * handover * operator_rotation_operators|='planned'|"
    "rotations_per_operator=rotations;stretch_minutes=v.quantize(stretch, '0.01');"
    "handover_minutes_total=v.quantize(lost, '0.01');"
    "productive_minutes=v.quantize(Decimal(shift_minutes * operator_rotation_operators) - "
    "lost, '0.01')|"
    "Rotation interval so no operator holds a bottleneck all shift.",
    "sewing-speed|seam_length_cm stitches_per_cm machine_spm handling_seconds|"
    "seam_cm:positive:seam_length_cm,density:positive:stitches_per_cm,spm:positive:machine_spm,"
    "handling:decimal:handling_seconds|!2:out_of_range:handling_seconds cannot be "
    "negative:handling_seconds:handling < 0;stitches=seam_cm * density;sewing_seconds=stitches "
    "/ spm * 60;cycle=sewing_seconds + handling|-|stitches=v.quantize(stitches, '1');"
    "sewing_seconds=v.quantize(sewing_seconds);cycle_seconds=v.quantize(cycle);"
    "pieces_per_hour=v.quantize(Decimal(3600) / cycle)|Cycle time and hourly output for one "
    "sewn seam..",
    "lay-fabric-cost|marker_length_m plies:i garments_per_marker:i price_cents_per_m:i "
    "wastage_bp:bp=0|marker:positive:marker_length_m,plies:positive_int+dec:plies,"
    "garments_per_marker:positive_int+dec:garments_per_marker,"
    "price:positive_int+dec:price_cents_per_m,wastage:bp_frac:wastage_bp|demand=marker * plies "
    "* (1 + wastage);lay_fabric_garments=garments_per_marker * plies;cost=demand * price|-|"
    "demand_m=v.quantize(demand);garments=int(lay_fabric_garments);"
    "lay_cost_cents=int(v.quantize(cost, '1'));cost_per_garment_cents=v.quantize(cost / "
    "lay_fabric_garments)|Fabric cost of one lay and per garment, wastage included.."
)

SEWING_CALCS: tuple[Calc, ...] = C.calcs + _SEWING_MODELS_1
