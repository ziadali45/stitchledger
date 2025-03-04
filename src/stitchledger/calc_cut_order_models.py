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


@C("order_pieces:i pieces_per_lay:i plies:i")
def cut_order_plan(values: Values) -> CalcResult:
    """Lays and plies to cut an order at the stated lay size.

    The last lay rarely fills; stating lays, total plies spread and
    the short final lay is what the fabric reservation is checked
    against before the first roll is issued.
    """
    order_pieces = values.positive_int("order_pieces")
    pieces_per_lay = values.positive_int("pieces_per_lay")
    plies_per_lay = values.positive_int("plies")
    lays = ceil(Decimal(order_pieces) / pieces_per_lay)
    final_lay = order_pieces - (lays - 1) * pieces_per_lay
    return "short_final_lay" if final_lay < pieces_per_lay / 2 else "lays_balanced", {
        "lays_needed": lays,
        "total_plies": lays * plies_per_lay,
        "final_lay_pieces": final_lay,
    }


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


@C("lay_length_m plies:i spreader_speed_m_per_minute ends:i=2")
def spreader_speed_plan(values: Values) -> CalcResult:
    """Spreading time for a lay from length, plies and machine speed.

    Each ply is a pass of the spreader plus end handling; total
    spreading minutes against cutting minutes states whether the
    spreader or the cutter paces the cutting room.
    """
    lay_length = values.positive("lay_length_m")
    ply_count = values.positive_int("plies")
    spreader_speed = values.positive("spreader_speed_m_per_minute")
    end_count = values.positive_int("ends")
    spread_metres = lay_length * ply_count
    spread_minutes = spread_metres / spreader_speed + Decimal(end_count * ply_count) / 10
    return "spreader_paces" if spread_minutes > 60 else "spreading_quick", {
        "spread_metres": v.quantize(spread_metres),
        "spread_minutes": v.quantize(spread_minutes),
        "minutes_per_ply": v.quantize(spread_minutes / ply_count, "0.0001"),
    }


@C("blade_life_plies:i plies_per_day:i blade_cost_cents:m")
def cutting_blade_life(values: Values) -> CalcResult:
    """Blade changes and cost from ply volume against blade life.

    A dull blade fuses synthetic plies and ragged edges become
    sewing defects; changes per week and cost per thousand plies
    state the maintenance rhythm the cutting room must keep.
    """
    blade_life = values.positive_int("blade_life_plies")
    plies_day = values.positive_int("plies_per_day")
    blade_cost = values.positive_int("blade_cost_cents")
    changes_week = Decimal(plies_day * 6) / blade_life
    return "blade_hungry" if changes_week > 3 else "blade_life_ok", {
        "changes_per_week": v.quantize(changes_week),
        "days_per_blade": v.quantize(Decimal(blade_life) / plies_day),
        "blade_cents_per_1000_plies": ceil(Decimal(blade_cost) * 1000 / blade_life),
    }


@C("bottleneck_pieces_per_day buffer_days rope_days")
def drum_buffer_rope(values: Values) -> CalcResult:
    """Buffer stock and release rope ahead of the bottleneck.

    The bottleneck sets the factory drumbeat; buffer pieces protect
    it from starvation and the rope releases work only as fast as
    the bottleneck consumes it, capping work in progress.
    """
    bottleneck_rate = values.positive("bottleneck_pieces_per_day")
    buffer_days = values.positive("buffer_days")
    rope_days = values.positive("rope_days")
    buffer_pieces = bottleneck_rate * buffer_days
    return "buffer_thin" if buffer_days < 1 else "bottleneck_protected", {
        "buffer_pieces": ceil(buffer_pieces),
        "release_ahead_days": v.quantize(rope_days),
        "wip_cap_pieces": ceil(bottleneck_rate * (buffer_days + rope_days)),
    }


@C("wip_pieces throughput_pieces_per_day max_lead_days")
def wip_cap_check(values: Values) -> CalcResult:
    """Work in progress against the cap its lead time allows.

    Little's law caps work in progress at throughput times lead
    time; pieces above the cap are lead time the buyer waits for
    without any sewing happening to their order.
    """
    wip_pieces = values.positive("wip_pieces")
    throughput = values.positive("throughput_pieces_per_day")
    max_lead = values.positive("max_lead_days")
    wip_cap = throughput * max_lead
    return "wip_over_cap" if wip_pieces > wip_cap else "flow_capped", {
        "wip_cap_pieces": v.quantize(wip_cap, "1"),
        "implied_lead_days": v.quantize(wip_pieces / throughput),
        "excess_pieces": v.quantize(max(wip_pieces - wip_cap, Decimal(0)), "1"),
    }


CUT_ORDER_MODEL_CALCS: tuple[Calc, ...] = C.calcs
