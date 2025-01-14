"""Sewing speed, lay cost and roll-yield arithmetic split from cutting calculators."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, floor, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("production")


@C("seam_length_cm stitches_per_cm machine_spm handling_seconds")
def sewing_speed(values: Values) -> dict[str, object]:
    """Cycle time and hourly output for one sewn seam."""
    seam_cm = values.positive("seam_length_cm")
    density = values.positive("stitches_per_cm")
    spm = values.positive("machine_spm")
    handling = values.decimal("handling_seconds")
    if handling < 0:
        raise unusable(
            "out_of_range", "handling_seconds cannot be negative", field="handling_seconds"
        )
    stitches = seam_cm * density
    sewing_seconds = stitches / spm * 60
    cycle = sewing_seconds + handling
    return {
        "stitches": v.quantize(stitches, "1"),
        "sewing_seconds": v.quantize(sewing_seconds),
        "cycle_seconds": v.quantize(cycle),
        "pieces_per_hour": v.quantize(Decimal(3600) / cycle),
    }


@C("marker_length_m plies:i garments_per_marker:i price_cents_per_m:i wastage_bp:bp=0")
def lay_fabric_cost(values: Values) -> dict[str, object]:
    """Fabric cost of one lay and per garment, wastage included."""
    marker = values.positive("marker_length_m")
    plies = Decimal(values.positive_int("plies"))
    garments_per_marker = Decimal(values.positive_int("garments_per_marker"))
    price = Decimal(values.positive_int("price_cents_per_m"))
    wastage = values.bp_frac("wastage_bp")
    demand = marker * plies * (1 + wastage)
    lay_fabric_garments = garments_per_marker * plies
    cost = demand * price
    return {
        "demand_m": v.quantize(demand),
        "garments": int(lay_fabric_garments),
        "lay_cost_cents": int(v.quantize(cost, "1")),
        "cost_per_garment_cents": v.quantize(cost / lay_fabric_garments),
    }


@C("consumption_m_per_garment garments_per_lay:i marker_efficiency_bp:bp end_loss_m=0.1")
def marker_length(values: Values) -> dict[str, object]:
    """Marker length from garment consumption and fabric width.

    Consumption per garment at a stated marker efficiency converts to
    marker metres for a lay of known plies; longer markers waste less
    end loss but need a longer table.
    """
    consumption = values.positive("consumption_m_per_garment")
    garments_per_lay = values.positive_int("garments_per_lay")
    efficiency_bp = values.bp_frac("marker_efficiency_bp")
    end_loss_m = values.decimal("end_loss_m")
    if not 0 < efficiency_bp <= 1 or end_loss_m < 0:
        raise unusable("out_of_range", "efficiency within 1..10000bp, end loss >= 0")
    net = consumption * garments_per_lay
    marker = net / efficiency_bp
    return verdict_payload(
        "planned",
        net_fabric_m=v.quantize(net, "0.01"),
        marker_length_m=v.quantize(marker, "0.01"),
        total_with_end_loss_m=v.quantize(marker + end_loss_m, "0.01"),
        end_loss_pct=pct(end_loss_m, marker + end_loss_m),
    )


@C("colour_size_cells:i pieces_per_cell:i bundle_size:i")
def bundle_ticket_count(values: Values) -> dict[str, object]:
    """Bundle tickets needed for a colour/size matrix at a bundle size.

    Tickets are per colour-size cell, so the count rounds up inside
    every cell; a single division of the order total understates it.
    """
    cells = values.positive_int("colour_size_cells")
    pieces_per_cell = values.positive_int("pieces_per_cell")
    bundle_size = values.positive_int("bundle_size")
    per_cell = ceil(Decimal(pieces_per_cell) / bundle_size)
    tickets = per_cell * cells
    naive = ceil(Decimal(cells * pieces_per_cell) / bundle_size)
    return verdict_payload(
        "planned",
        tickets_per_cell=per_cell,
        total_tickets=tickets,
        naive_tickets=naive,
        extra_tickets_from_cells=tickets - naive,
    )


@C("roll_length_m defect_bp:bp remnant_m=0 consumption_m_per_garment")
def fabric_roll_yield(values: Values) -> dict[str, object]:
    """Garments yielded by one fabric roll after defects and remnants.

    Inspected metres lose the defective share and the end remnant
    before a single garment is cut; yield per roll is what fabric
    ordering should divide by, not nominal roll length.
    """
    roll_m = values.positive("roll_length_m")
    defect_bp = values.bp_frac("defect_bp")
    remnant_m = values.decimal("remnant_m")
    consumption = values.positive("consumption_m_per_garment")
    if remnant_m < 0 or remnant_m >= roll_m:
        raise unusable("out_of_range", "remnant must be below roll length")
    usable = roll_m * (1 - defect_bp) - remnant_m
    if usable <= 0:
        raise unusable("out_of_range", "defects and remnant consume the roll")
    return verdict_payload(
        "yielded",
        usable_m=v.quantize(usable, "0.01"),
        garments=floor(usable / consumption),
        yield_pct=pct(usable, roll_m),
    )


@C("shift_minutes:i max_stretch_minutes:i handover_minutes=2 operators:i")
def operator_rotation(values: Values) -> dict[str, object]:
    """Rotation interval so no operator holds a bottleneck all shift.

    Fatigue defects rise with continuous time on one operation; the
    plan splits the shift into rotations at a stated maximum stretch
    and counts handovers, which themselves cost minutes.
    """
    shift_minutes = values.positive_int("shift_minutes")
    max_stretch = values.positive_int("max_stretch_minutes")
    handover = values.decimal("handover_minutes")
    operator_rotation_operators = values.positive_int("operators")
    if handover < 0 or max_stretch > shift_minutes:
        raise unusable("out_of_range", "stretch must fit the shift, handover >= 0")
    rotations = ceil(Decimal(shift_minutes) / max_stretch)
    stretch = Decimal(shift_minutes) / rotations
    lost = Decimal(rotations - 1) * handover * operator_rotation_operators
    return verdict_payload(
        "planned",
        rotations_per_operator=rotations,
        stretch_minutes=v.quantize(stretch, "0.01"),
        handover_minutes_total=v.quantize(lost, "0.01"),
        productive_minutes=v.quantize(
            Decimal(shift_minutes * operator_rotation_operators) - lost, "0.01"
        ),
    )


SEWING_CALCS: tuple[Calc, ...] = C.calcs
