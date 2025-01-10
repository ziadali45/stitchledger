"""Cutting, fabric-use and machine arithmetic split from production calculators."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_operations import OPERATIONS_CALCS
from stitchledger.calc_sewing import SEWING_CALCS
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    ceil,
    d,
    floor,
    grouped,
    i,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("production")


@C("wip_pieces:i daily_output", name="wip-days")
def bundle_wip_days(values: Values) -> dict[str, object]:
    """Days of work in progress sitting between cutting and packing."""
    wip = Decimal(i(values, "wip_pieces"))
    daily = positive(values, "daily_output")
    return {"wip_days": v.quantize(wip / daily), "wip_pieces": int(wip)}


@C("overtime_hours hourly_rate_cents:i multiplier=1.5 operators:i")
def overtime_cost(values: Values) -> dict[str, object]:
    """Overtime premium over base pay for a line and period."""
    overtime_cost_hours = d(values, "overtime_hours")
    overtime_cost_rate = Decimal(i(values, "hourly_rate_cents"))
    multiplier = positive(values, "multiplier")
    overtime_cost_operators = Decimal(i(values, "operators"))
    overtime_cost_total = (
        overtime_cost_hours * overtime_cost_rate * multiplier * overtime_cost_operators
    )
    premium = overtime_cost_hours * overtime_cost_rate * (multiplier - 1) * overtime_cost_operators
    return {
        "overtime_cost_cents": ceil(overtime_cost_total),
        "premium_cents": ceil(premium),
        "overtime_cost_usd": v.format_money(ceil(overtime_cost_total)),
    }


@C("cut_pieces:i shipped_pieces:i allowed_short_bp:bp=100")
def cut_to_ship(values: Values) -> dict[str, object]:
    """Shortage between pieces cut and pieces shipped, with verdict."""
    cut = i(values, "cut_pieces")
    shipped = i(values, "shipped_pieces")
    allowed_bp = bp_frac(values, "allowed_short_bp")
    short = cut - shipped
    short_pct = pct(Decimal(short), Decimal(cut)) if cut else Decimal(0)
    return verdict_payload(
        "within_allowance" if Decimal(short) <= Decimal(cut) * allowed_bp else "excess_shortage",
        short_pieces=short,
        short_pct=short_pct,
    )


@C("remnant_m consumption_m min_piece_m=0.5")
def remnant_usable(values: Values) -> dict[str, object]:
    """Whether a fabric remnant can still cut whole garments."""
    remnant = d(values, "remnant_m")
    consumption = positive(values, "consumption_m")
    min_piece = d(values, "min_piece_m")
    remnant_usable_garments = floor(remnant / consumption)
    leftover = remnant - remnant_usable_garments * consumption
    return {
        "garments": remnant_usable_garments,
        "leftover_m": v.quantize(leftover),
        "leftover_usable": leftover >= min_piece,
    }


@C("seam_length_m thread_ratio quantity:i cone_metres")
def thread_consumption(values: Values) -> dict[str, object]:
    """Thread metres per garment from seam length and stitch density."""
    seam_m = positive(values, "seam_length_m")
    ratio_factor = positive(values, "thread_ratio")
    qty = Decimal(i(values, "quantity"))
    per_garment = seam_m * ratio_factor
    cones = ceil(per_garment * qty / positive(values, "cone_metres"))
    return {
        "thread_per_garment_m": v.quantize(per_garment),
        "total_thread_m": v.quantize(per_garment * qty),
        "cones_required": cones,
    }


@C("pitch_minutes bundle_size:i shift_minutes=480 efficiency_bp:bp=10000")
def bundle_throughput(values: Values) -> dict[str, object]:
    """Bundles and pieces a line clears per shift at a given pitch."""
    pitch = positive(values, "pitch_minutes")
    bundle_size = positive_int(values, "bundle_size")
    minutes = positive(values, "shift_minutes")
    efficiency = bp_frac(values, "efficiency_bp")
    bundle_throughput_pieces = minutes / pitch * efficiency
    return {
        "pieces_per_shift": v.quantize(bundle_throughput_pieces, "0.01"),
        "bundles_per_shift": v.quantize(bundle_throughput_pieces / bundle_size, "0.01"),
        "minutes_per_bundle": v.quantize(pitch * bundle_size, "0.01"),
    }


@C("marker_length_m fabric_width_m pattern_area_m2 garments_in_marker:i")
def cutting_waste(values: Values) -> dict[str, object]:
    """Marker waste: fabric area laid versus garment pattern area."""
    marker_area = positive(values, "marker_length_m") * positive(values, "fabric_width_m")
    pattern_area = positive(values, "pattern_area_m2") * Decimal(i(values, "garments_in_marker"))
    if pattern_area > marker_area:
        raise unusable("out_of_range", "pattern area exceeds marker area")
    waste = marker_area - pattern_area
    return {
        "marker_area_m2": v.quantize(marker_area, "0.0001"),
        "pattern_area_m2": v.quantize(pattern_area, "0.0001"),
        "waste_m2": v.quantize(waste, "0.0001"),
        "waste_pct": pct(waste, marker_area),
        "efficiency_pct": pct(pattern_area, marker_area),
    }


@C("total_smv operators:i pitch_minutes shift_minutes=480")
def balance_loss(values: Values) -> dict[str, object]:
    """Output lost to line imbalance: theoretical versus bottleneck pitch."""
    total_smv = positive(values, "total_smv")
    balance_loss_operators = positive_int(values, "operators")
    pitch = positive(values, "pitch_minutes")
    minutes = positive(values, "shift_minutes")
    theoretical = total_smv / balance_loss_operators
    if pitch < theoretical:
        raise unusable("out_of_range", "pitch cannot beat the theoretical pitch")
    ideal = minutes / theoretical
    actual = minutes / pitch
    return {
        "theoretical_pitch_minutes": v.quantize(theoretical, "0.0001"),
        "ideal_pieces": v.quantize(ideal, "0.01"),
        "actual_pieces": v.quantize(actual, "0.01"),
        "lost_pieces": v.quantize(ideal - actual, "0.01"),
        "balance_efficiency_pct": pct(theoretical, pitch),
    }


@C("breaks:i pieces:i operator_hours")
def needle_break_rate(values: Values) -> dict[str, object]:
    """Needle breaks per thousand pieces and per operator hour."""
    breaks = i(values, "breaks")
    needle_break_pieces = positive_int(values, "pieces")
    needle_break_hours = positive(values, "operator_hours")
    return verdict_payload(
        "investigate" if breaks * 1000 > needle_break_pieces else "normal",
        breaks_per_thousand_pieces=v.quantize(
            Decimal(breaks * 1000) / needle_break_pieces, "0.0001"
        ),
        breaks_per_operator_hour=v.quantize(Decimal(breaks) / needle_break_hours, "0.0001"),
        pieces_between_breaks=v.quantize(Decimal(needle_break_pieces) / breaks, "0.01")
        if breaks
        else None,
    )


@C("machines:i shift_minutes=480 downtime_minutes_per_machine")
def machine_utilisation(values: Values) -> dict[str, object]:
    """Running share of available machine-minutes after downtime."""
    machines = positive_int(values, "machines")
    shift = positive(values, "shift_minutes")
    downtime = d(values, "downtime_minutes_per_machine")
    if downtime > shift:
        raise unusable(
            "out_of_range", "downtime cannot exceed the shift", field="downtime_minutes_per_machine"
        )
    available = Decimal(machines) * shift
    lost = Decimal(machines) * downtime
    running = available - lost
    return {
        "available_machine_minutes": v.quantize(available, "0.01"),
        "running_machine_minutes": v.quantize(running, "0.01"),
        "lost_machine_minutes": v.quantize(lost, "0.01"),
        "utilisation_pct": pct(running, available),
    }


@C("changeovers:i minutes_per_changeover shift_minutes=480 pitch_minutes")
def changeover_loss(values: Values) -> dict[str, object]:
    """Pieces lost to style changeovers inside one shift.

    Each changeover stops the line for its stated minutes; at the
    balanced pitch those minutes convert directly to pieces that
    cannot be sewn, which is the number planning must recover.
    """
    changeovers = i(values, "changeovers")
    minutes_each = positive(values, "minutes_per_changeover")
    shift = positive(values, "shift_minutes")
    pitch = positive(values, "pitch_minutes")
    lost = Decimal(changeovers) * minutes_each
    if lost > shift:
        raise unusable("out_of_range", "changeover minutes exceed the shift", field="changeovers")
    return {
        "lost_minutes": v.quantize(lost, "0.01"),
        "productive_minutes": v.quantize(shift - lost, "0.01"),
        "pieces_lost": v.quantize(lost / pitch, "0.01"),
        "pieces_remaining_capacity": v.quantize((shift - lost) / pitch, "0.01"),
        "loss_pct": pct(lost, shift),
    }


CUTTING_CALCS: tuple[Calc, ...] = C.calcs + SEWING_CALCS + OPERATIONS_CALCS
