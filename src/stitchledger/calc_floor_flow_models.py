"""Floor-flow arithmetic for cutting, sewing, finishing and packing.

Marker ratios, lay heights, bundle queues, line cover, needle and
thread rhythms, finishing stations and carton splits are stated as
exact declared rows, so a supervisor can price a plan before cloth
is spread or a line is rebalanced.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

FLOOR_FLOW_CALCS = model_rows("production",
    "marker-ratio-mix-plan|s_ratio:i m_ratio:i l_ratio:i s_qty:i m_qty:i l_qty:i|"
    "s_ratio:positive_int:s_ratio,m_ratio:positive_int:m_ratio,l_ratio:positive_int:l_ratio,"
    "s_qty:positive_int:s_qty,m_qty:positive_int:m_qty,l_qty:positive_int:l_qty|"
    "markers=max(ceil(Decimal(s_qty) / s_ratio), ceil(Decimal(m_qty) / m_ratio),"
    " ceil(Decimal(l_qty) / l_ratio));order_qty=s_qty + m_qty + l_qty;"
    "overcut=markers * (s_ratio + m_ratio + l_ratio) - order_qty|"
    "overcut_heavy ratio_balanced overcut * 20 > order_qty|"
    "markers=markers;cut_s=markers * s_ratio;cut_m=markers * m_ratio;cut_l=markers * l_ratio;"
    "overcut_pieces=overcut;overcut_pct=pct(Decimal(overcut), Decimal(order_qty))|"
    "Markers a size ratio needs and the overcut each size carries.~"
    "The size needing most markers sets the lay count, so the other sizes "
    "overcut by the ratio; stating that overcut before spreading is what "
    "keeps a ratio marker from quietly cutting stock nobody ordered.",
    "lay-height-limit|plies:i ply_thickness_mm max_height_mm garments_per_marker:i|"
    "plies:positive_int:plies,thickness:positive:ply_thickness_mm,"
    "max_height:positive:max_height_mm,garments:positive_int:garments_per_marker|"
    "!2:out_of_range:one ply cannot exceed the cutter height:ply_thickness_mm:"
    "thickness > max_height;max_plies=floor(max_height / thickness);"
    "lays=ceil(Decimal(plies) / max_plies);last_plies=plies - (lays - 1) * max_plies|"
    "split_lay single_lay lays > 1|"
    "max_plies_per_lay=max_plies;lays_required=lays;last_lay_plies=last_plies;"
    "tallest_lay_height_mm=v.quantize(min(plies, max_plies) * thickness, '0.1');"
    "pieces=plies * garments|"
    "Lays a ply count splits into under the cutter height limit.~"
    "Compressed ply thickness against the knife height caps plies per lay, "
    "so a tall order becomes several lays with a short last lay whose "
    "spreading time still has to be staffed.",
    "end-loss-allowance|marker_length_m end_loss_cm plies:i garments_per_marker:i|"
    "marker:positive:marker_length_m,end_loss:positive:end_loss_cm,"
    "plies:positive_int:plies,garments:positive_int:garments_per_marker|"
    "net=marker * plies;loss=2 * end_loss / 100 * plies;gross=net + loss;"
    "loss_pct=pct(loss, gross)|end_loss_high end_loss_held loss_pct > 2|"
    "net_metres=v.quantize(net);end_loss_metres=v.quantize(loss);"
    "gross_metres=v.quantize(gross);loss_pct=loss_pct;"
    "metres_per_garment=v.quantize(gross / (plies * garments), '0.0001')|"
    "Fabric a lay consumes once both end losses are spread.~"
    "Every ply loses cloth at both table ends, and on short markers that "
    "fixed loss is a real share of consumption rather than rounding.",
    "roll-lay-yield|roll_length_m marker_length_m garments_per_marker:i splice_m=0.1 "
    "min_reusable_m=2|"
    "roll:positive:roll_length_m,marker:positive:marker_length_m,"
    "garments:positive_int:garments_per_marker,splice:decimal:splice_m,"
    "min_reusable:positive:min_reusable_m|"
    "effective=marker + splice;lays=floor(roll / effective);"
    "!2:out_of_range:roll is shorter than one marker with splice:roll_length_m:lays < 1;"
    "used=lays * marker;remainder=roll - lays * effective|"
    "remainder_reusable remainder_scrap remainder >= min_reusable|"
    "lays_per_roll=lays;pieces_per_roll=lays * garments;"
    "remainder_metres=v.quantize(remainder);utilisation_pct=pct(used, roll)|"
    "Whole lays a roll yields after splice allowance, and its remainder.~"
    "Splices consume cloth between lays, so roll length divided by marker "
    "length alone overstates lays and hides whether the tail is reusable.",
)
