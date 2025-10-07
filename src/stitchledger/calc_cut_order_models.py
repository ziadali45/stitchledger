"""Cut-order and flow planning arithmetic for the cutting room.

A cut order turns an order quantity into lays, markers and bundles
the sewing lines can absorb. These calculators state lays needed,
nesting gaps, spreader time, blade life and the work-in-progress
cap that keeps the cutting room ahead of sewing without flooding it.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("planning")


@C("marker_length_m pattern_area_m2 fabric_width_m")
def marker_nesting_gap(values: Values) -> CalcResult:
    """Marker efficiency from pattern area inside the marker rectangle.

    Nesting gaps are cloth bought and thrown away; efficiency from
    pattern area over marker area is the figure the marker maker is
    judged by before the lay is spread.
    """
    marker_length = values.positive("marker_length_m")
    pattern_area = values.positive("pattern_area_m2")
    fabric_width = values.positive("fabric_width_m")
    marker_area = marker_length * fabric_width
    if pattern_area > marker_area:
        raise out_of_range("pattern area exceeds the marker rectangle", field="pattern_area_m2")
    efficiency = pattern_area / marker_area
    return "marker_wasteful" if efficiency < Decimal("0.8") else "marker_tight", {
        "marker_efficiency_pct": v.quantize(efficiency * 100),
        "gap_area_m2": v.quantize(marker_area - pattern_area),
        "marker_area_m2": v.quantize(marker_area),
    }


@C("changeover_minutes:i changeovers:i shift_minutes=480 output_pieces:i")
def line_changeover_plan(values: Values) -> CalcResult:
    """Capacity lost to style changeovers across a shift.

    Every style change stops the line for rebalancing; minutes lost
    and pieces forgone at the stated output rate price small-order
    variety against the long runs the line prefers.
    """
    changeover_minutes = values.positive_int("changeover_minutes")
    changeover_count = values.positive_int("changeovers")
    shift_minutes = values.positive("shift_minutes")
    output_pieces = values.positive_int("output_pieces")
    lost_minutes = changeover_minutes * changeover_count
    if lost_minutes >= shift_minutes:
        raise out_of_range("changeovers consume the whole shift", field="changeovers")
    return "changeover_heavy" if lost_minutes > shift_minutes / 10 else "changeover_light", {
        "lost_minutes": lost_minutes,
        "lost_share_pct": v.quantize(Decimal(lost_minutes) * 100 / shift_minutes),
        "pieces_forgone": ceil(Decimal(output_pieces * lost_minutes) / shift_minutes),
    }


C.models(
    "cut-order-plan|order_pieces:i pieces_per_lay:i plies:i|"
    "order_pieces:positive_int:order_pieces,pieces_per_lay:positive_int:pieces_per_lay,"
    "plies_per_lay:positive_int:plies|lays=ceil(Decimal(order_pieces) / pieces_per_lay);"
    "final_lay=order_pieces - (lays - 1) * pieces_per_lay|short_final_lay lays_balanced "
    "final_lay < pieces_per_lay / 2|lays_needed=lays;total_plies=lays * plies_per_lay;"
    "final_lay_pieces=final_lay|Lays and plies to cut an order at the stated lay size.~The "
    "last lay rarely fills, stating lays, total plies spread and the short final lay is what "
    "the fabric reservation is checked against before the first roll is issued.",
    "spreader-speed-plan|lay_length_m plies:i spreader_speed_m_per_minute ends:i=2|"
    "lay_length:positive:lay_length_m,ply_count:positive_int:plies,"
    "spreader_speed:positive:spreader_speed_m_per_minute,end_count:positive_int:ends|"
    "spread_metres=lay_length * ply_count;spread_minutes=spread_metres / spreader_speed + "
    "Decimal(end_count * ply_count) / 10|spreader_paces spreading_quick spread_minutes > 60|"
    "spread_metres=v.quantize(spread_metres);spread_minutes=v.quantize(spread_minutes);"
    "minutes_per_ply=v.quantize(spread_minutes / ply_count, '0.0001')|Spreading time for a lay "
    "from length, plies and machine speed.~Each ply is a pass of the spreader plus end "
    "handling, total spreading minutes against cutting minutes states whether the spreader or "
    "the cutter paces the cutting room.",
    "cutting-blade-life|blade_life_plies:i plies_per_day:i blade_cost_cents:m|"
    "blade_life:positive_int:blade_life_plies,plies_day:positive_int:plies_per_day,"
    "blade_cost:positive_int:blade_cost_cents|changes_week=Decimal(plies_day * 6) / blade_life|"
    "blade_hungry blade_life_ok changes_week > 3|changes_per_week=v.quantize(changes_week);"
    "days_per_blade=v.quantize(Decimal(blade_life) / plies_day);"
    "blade_cents_per_1000_plies=ceil(Decimal(blade_cost) * 1000 / blade_life)|Blade changes "
    "and cost from ply volume against blade life.~A dull blade fuses synthetic plies and "
    "ragged edges become sewing defects, changes per week and cost per thousand plies state "
    "the maintenance rhythm the cutting room must keep.",
    "drum-buffer-rope|bottleneck_pieces_per_day buffer_days rope_days|"
    "bottleneck_rate:positive:bottleneck_pieces_per_day,buffer_days:positive:buffer_days,"
    "rope_days:positive:rope_days|buffer_pieces=bottleneck_rate * buffer_days|buffer_thin "
    "bottleneck_protected buffer_days < 1|buffer_pieces=ceil(buffer_pieces);"
    "release_ahead_days=v.quantize(rope_days);wip_cap_pieces=ceil(bottleneck_rate * "
    "(buffer_days + rope_days))|Buffer stock and release rope ahead of the bottleneck.~The "
    "bottleneck sets the factory drumbeat, buffer pieces protect it from starvation and the "
    "rope releases work only as fast as the bottleneck consumes it, capping work in progress.",
    "wip-cap-check|wip_pieces throughput_pieces_per_day max_lead_days|"
    "wip_pieces:positive:wip_pieces,throughput:positive:throughput_pieces_per_day,"
    "max_lead:positive:max_lead_days|wip_cap=throughput * max_lead|wip_over_cap flow_capped "
    "wip_pieces > wip_cap|wip_cap_pieces=v.quantize(wip_cap, '1');"
    "implied_lead_days=v.quantize(wip_pieces / throughput);"
    "excess_pieces=v.quantize(max(wip_pieces - wip_cap, Decimal(0)), '1')|Work in progress "
    "against the cap its lead time allows.~Little's law caps work in progress at throughput "
    "times lead time, pieces above the cap are lead time the buyer waits for without any "
    "sewing happening to their order.",
    "yamazumi-balance|total_smv_minutes operators:i target_output:i shift_minutes=480|"
    "total_smv:positive:total_smv_minutes,operator_count:positive_int:operators,"
    "target_output:positive_int:target_output,shift_minutes:positive:shift_minutes|"
    "takt=shift_minutes / target_output;load_each=total_smv / operator_count|"
    "operator_overloaded line_balanced load_each > takt|takt_minutes=v.quantize(takt, "
    "'0.0001');load_per_operator_minutes=v.quantize(load_each, '0.0001');"
    "balance_efficiency_pct=v.quantize(total_smv * 100 / (operator_count * takt))|Operator "
    "load against takt for a balanced sewing line.~Yamazumi stacking assigns operations so "
    "each operator's load sits at takt, load over takt is the operator who starves the line, "
    "load far under is paid idle time.",
    "operator-assignment-cost|operators:i wage_per_hour:m shift_hours output_pieces:i|"
    "operator_count:positive_int:operators,wage_cents:positive_int:wage_per_hour,"
    "shift_hours:positive:shift_hours,output_pieces:positive_int:output_pieces|"
    "labour_cents=Decimal(operator_count * wage_cents) * shift_hours|labour_heavy labour_lean "
    "labour_cents / output_pieces > 200|labour_cost_cents=ceil(labour_cents);"
    "cost_per_piece_cents=v.quantize(labour_cents / output_pieces);"
    "pieces_per_operator=v.quantize(Decimal(output_pieces) / operator_count)|Labour cost per "
    "piece for the stated operator assignment.~Assigning an extra operator only pays if output "
    "rises with it, cost per piece at the stated assignment is the figure compared against the "
    "SMV cost the buyer price was built from.",
    "size-ratio-fit|order_pieces:i size_share_bp:bp marker_pieces:i|"
    "order_pieces:positive_int:order_pieces,size_share:bp_frac:size_share_bp,"
    "marker_pieces:positive_int:marker_pieces|size_demand=Decimal(order_pieces) * size_share;"
    "markers_needed=size_demand / marker_pieces|ratio_mismatch ratio_fits markers_needed != "
    "int(markers_needed)|size_demand_pieces=v.quantize(size_demand, '1');"
    "markers_for_size=v.quantize(markers_needed);overcut_pieces=ceil(markers_needed) * "
    "marker_pieces - int(size_demand)|Size quantity against the marker ratio that must cut "
    "it.~A size whose order share does not match the marker ratio leaves overcut sizes or a "
    "short size at packing, the fit states pieces of the size per marker against the share the "
    "order demands.",
    "colourway-break-even|setup_cost:m margin_per_piece:m minimum_pieces:i|"
    "setup_cents:positive_int:setup_cost,margin_cents:positive_int:margin_per_piece,"
    "minimum_pieces:positive_int:minimum_pieces|break_even=ceil(Decimal(setup_cents) / "
    "margin_cents)|colourway_unviable colourway_pays break_even > minimum_pieces|"
    "break_even_pieces=break_even;"
    "setup_per_minimum_piece_cents=v.quantize(Decimal(setup_cents) / minimum_pieces);"
    "margin_at_minimum_cents=minimum_pieces * margin_cents - setup_cents|Pieces a colourway "
    "must sell to carry its setup cost.~Each colourway pays dye, lab-dip and trim setup before "
    "the first garment, break-even pieces against the stated minimum order is the decision to "
    "offer the colour at all.",
    "bundle-launch-rhythm|bundles_per_day:i bundle_pieces:i shift_minutes=480|"
    "bundles_day:positive_int:bundles_per_day,bundle_pieces:positive_int:bundle_pieces,"
    "shift_minutes:positive:shift_minutes|interval=shift_minutes / bundles_day|launch_bursty "
    "launch_even interval < 5|launch_interval_minutes=v.quantize(interval);"
    "pieces_per_day=bundles_day * bundle_pieces;"
    "bundles_per_hour=v.quantize(Decimal(bundles_day) * 60 / shift_minutes)|Bundle launch "
    "interval that feeds the line evenly.~Bundles launched in bursts flood the first "
    "operations and starve the last, the interval between launches at the stated bundle size "
    "is the rhythm the cutting room should release work at.",
)

CUT_ORDER_MODEL_CALCS: tuple[Calc, ...] = C.calcs
