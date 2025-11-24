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

from stitchledger.engine import Calc, grouped

C = grouped("production")


C.models(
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

PRINTING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
