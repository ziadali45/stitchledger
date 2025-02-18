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

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("production")


@C("garments:i colours:i ink_grams_per_garment_colour waste_bp:bp=1000 ink_cost_cents_per_kg:i")
def screen_print_ink_usage(values: Values) -> dict[str, object]:
    """Screen-print ink by colour count, with make-ready waste stated.

    Ink is laid per colour pass, so a four-colour print is not a
    one-colour print with prettier art. Waste covers screen
    make-ready, test pulls and wash-up; total kilograms and cost
    follow from garments, colours and the stated grams.
    """
    garments = values.positive_int("garments")
    colours = values.positive_int("colours")
    grams = values.positive("ink_grams_per_garment_colour")
    waste = values.bp_frac("waste_bp")
    cost_per_kg = values.positive_int("ink_cost_cents_per_kg")
    if waste < 0:
        raise out_of_range("waste_bp must not be negative", field="waste_bp")
    net_grams = Decimal(garments * colours) * grams
    total_grams = net_grams * (1 + waste)
    total_kg = total_grams / 1000
    return verdict_payload(
        "ink_costed",
        net_ink_kg=v.quantize(net_grams / 1000, "0.001"),
        total_ink_kg=v.quantize(total_kg, "0.001"),
        ink_per_garment_grams=v.quantize(total_grams / garments),
        ink_cost_cents=ceil(total_kg * cost_per_kg),
        cost_per_garment_cents=v.quantize(total_kg * cost_per_kg / garments),
    )


@C(
    "pieces:i placements_per_piece:i seconds_per_placement operators:i "
    "shift_minutes:i=480 efficiency_bp:bp=8000"
)
def print_placement_capacity(values: Values) -> dict[str, object]:
    """Placement capacity: operator-minutes against shift capacity.

    Each placement is handled, aligned and pulled; seconds per
    placement over all placements is the labour content. Capacity
    applies stated efficiency to operator shift minutes, and
    operators needed prices the crew the order actually requires.
    """
    pieces = values.positive_int("pieces")
    placements_each = values.positive_int("placements_per_piece")
    seconds = values.positive("seconds_per_placement")
    operators = values.positive_int("operators")
    shift = values.positive_int("shift_minutes")
    efficiency = values.bp_frac("efficiency_bp")
    if efficiency <= 0 or efficiency > 1:
        raise out_of_range("efficiency_bp must be inside 1..10000", field="efficiency_bp")
    placements = pieces * placements_each
    needed_minutes = Decimal(placements) * seconds / 60
    capacity_minutes = Decimal(operators * shift) * efficiency
    per_operator = Decimal(shift) * efficiency
    return verdict_payload(
        "capacity_sufficient" if needed_minutes <= capacity_minutes else "capacity_shortfall",
        total_placements=placements,
        operator_minutes_needed=v.quantize(needed_minutes, "0.1"),
        capacity_minutes=v.quantize(capacity_minutes, "0.1"),
        operators_needed=ceil(needed_minutes / per_operator),
        shifts_needed=v.quantize(needed_minutes / capacity_minutes),
        utilisation_pct=pct(needed_minutes, capacity_minutes),
    )


@C("belt_length_m belt_speed_m_per_min pieces_per_metre cure_seconds_required")
def curing_tunnel_throughput(values: Values) -> dict[str, object]:
    """Curing dwell the belt delivers against the dwell ink requires.

    Throughput is pieces per metre times belt speed; dwell is belt
    length over speed. Speeding the belt raises output and cuts
    cure in the same motion, so an under-cured verdict names the
    trade instead of letting wash-fastness find it later.
    """
    length = values.positive("belt_length_m")
    speed = values.positive("belt_speed_m_per_min")
    pieces_per_metre = values.positive("pieces_per_metre")
    required = values.positive("cure_seconds_required")
    dwell_seconds = length / speed * 60
    max_speed = length * 60 / required
    return verdict_payload(
        "cure_sufficient" if dwell_seconds >= required else "under_cured",
        dwell_seconds=v.quantize(dwell_seconds, "0.1"),
        cure_seconds_required=v.quantize(required, "0.1"),
        dwell_margin_seconds=v.quantize(dwell_seconds - required, "0.1"),
        throughput_pieces_per_hour=v.quantize(pieces_per_metre * speed * 60, "0.1"),
        max_belt_speed_m_per_min=v.quantize(max_speed),
        max_throughput_pieces_per_hour=v.quantize(pieces_per_metre * max_speed * 60, "0.1"),
    )


@C(
    "stitches_per_piece:i pieces:i thread_metres_per_1000_stitches "
    "waste_bp:bp=800 cone_metres:i=5000"
)
def embroidery_thread_usage(values: Values) -> dict[str, object]:
    """Embroidery thread metres and cones from stitch count.

    Thread consumption follows stitches, not garment size: a dense
    chest logo out-consumes a large outline. Waste covers trims,
    colour changes and bobbin ends; cones round up because a part
    cone still has to be bought and threaded.
    """
    stitches = values.positive_int("stitches_per_piece")
    pieces = values.positive_int("pieces")
    metres_per_1000 = values.positive("thread_metres_per_1000_stitches")
    waste = values.bp_frac("waste_bp")
    cone = values.positive_int("cone_metres")
    if waste < 0:
        raise out_of_range("waste_bp must not be negative", field="waste_bp")
    net = Decimal(stitches * pieces) / 1000 * metres_per_1000
    total = net * (1 + waste)
    return verdict_payload(
        "thread_costed",
        net_thread_metres=v.quantize(net, "0.1"),
        total_thread_metres=v.quantize(total, "0.1"),
        thread_per_piece_metres=v.quantize(total / pieces),
        cones_needed=ceil(total / cone),
        total_stitches=stitches * pieces,
    )


@C("pieces:i press_seconds load_unload_seconds presses:i shift_minutes:i=480 efficiency_bp:bp=8500")
def heat_transfer_press_plan(values: Values) -> dict[str, object]:
    """Heat-transfer press capacity from full cycle time.

    The press cycle is dwell plus load and unload; quoting dwell
    alone overstates capacity by the handling share. Capacity per
    press applies stated efficiency, and presses needed is the
    ceiling the order requires in one shift.
    """
    pieces = values.positive_int("pieces")
    press_seconds = values.positive("press_seconds")
    handling = values.decimal("load_unload_seconds")
    presses = values.positive_int("presses")
    shift = values.positive_int("shift_minutes")
    efficiency = values.bp_frac("efficiency_bp")
    if handling < 0 or efficiency <= 0 or efficiency > 1:
        raise out_of_range("handling not negative, efficiency_bp inside 1..10000")
    cycle = press_seconds + handling
    capacity_each = Decimal(shift * 60) * efficiency / cycle
    capacity = capacity_each * presses
    return verdict_payload(
        "capacity_sufficient" if Decimal(pieces) <= capacity else "capacity_shortfall",
        cycle_seconds=v.quantize(cycle, "0.1"),
        handling_share_pct=pct(handling, cycle),
        capacity_per_press_shift=v.quantize(capacity_each, "0.1"),
        total_capacity_shift=v.quantize(capacity, "0.1"),
        presses_needed=ceil(Decimal(pieces) / capacity_each),
        utilisation_pct=pct(Decimal(pieces), capacity),
    )


@C("pieces:i applique_area_cm2 fabric_width_cm waste_bp:bp=1200 fabric_cost_cents_per_m:i")
def applique_fabric_usage(values: Values) -> dict[str, object]:
    """Applique fabric metres from piece area across fabric width.

    Cut applique shapes nest imperfectly; stated waste covers the
    skeleton between shapes. Area over usable width gives metres,
    so a wider fabric genuinely buys fewer metres for the same art.
    """
    pieces = values.positive_int("pieces")
    area_cm2 = values.positive("applique_area_cm2")
    width_cm = values.positive("fabric_width_cm")
    waste = values.bp_frac("waste_bp")
    cost_per_m = values.positive_int("fabric_cost_cents_per_m")
    if waste < 0:
        raise out_of_range("waste_bp must not be negative", field="waste_bp")
    total_area_m2 = Decimal(pieces) * area_cm2 / 10000 * (1 + waste)
    metres = total_area_m2 / (width_cm / 100)
    return verdict_payload(
        "applique_costed",
        total_area_m2=v.quantize(total_area_m2),
        fabric_metres=v.quantize(metres),
        metres_per_piece=v.quantize(metres / pieces, "0.0001"),
        fabric_cost_cents=ceil(metres * cost_per_m),
    )


@C(
    "garments:i print_area_m2_per_garment paste_grams_per_m2 "
    "activator_bp:bp=600 paste_cost_cents_per_kg:i"
)
def discharge_print_chemical(values: Values) -> dict[str, object]:
    """Discharge paste and activator from printed area per garment.

    Discharge paste is mixed with activator shortly before printing
    and cannot be stored mixed, so both legs are stated: paste
    kilograms for the run and activator grams at the stated share.
    Over-mixing is waste the area arithmetic makes visible.
    """
    garments = values.positive_int("garments")
    area = values.positive("print_area_m2_per_garment")
    grams_per_m2 = values.positive("paste_grams_per_m2")
    activator = values.bp_frac("activator_bp")
    cost_per_kg = values.positive_int("paste_cost_cents_per_kg")
    if activator <= 0 or activator >= 1:
        raise out_of_range("activator_bp must be inside 1..9999", field="activator_bp")
    paste_grams = Decimal(garments) * area * grams_per_m2
    paste_kg = paste_grams / 1000
    return verdict_payload(
        "discharge_costed",
        total_print_area_m2=v.quantize(Decimal(garments) * area),
        paste_kg=v.quantize(paste_kg, "0.001"),
        activator_grams=v.quantize(paste_grams * activator, "0.1"),
        paste_per_garment_grams=v.quantize(paste_grams / garments),
        paste_cost_cents=ceil(paste_kg * cost_per_kg),
    )


PRINTING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
