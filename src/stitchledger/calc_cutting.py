"""Cutting, fabric-use and machine arithmetic split from production calculators."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_operations import OPERATIONS_CALCS
from stitchledger.calc_sewing import SEWING_CALCS
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range

C = grouped("production")


@C("wip_pieces:i daily_output", name="wip-days")
def bundle_wip_days(values: Values) -> dict[str, object]:
    """Days of work in progress sitting between cutting and packing."""
    wip = Decimal(values.integer("wip_pieces"))
    daily = values.positive("daily_output")
    return {"wip_days": v.quantize(wip / daily), "wip_pieces": int(wip)}


@C("overtime_hours hourly_rate_cents:i multiplier=1.5 operators:i")
def overtime_cost(values: Values) -> dict[str, object]:
    """Overtime premium over base pay for a line and period."""
    overtime_cost_hours = values.decimal("overtime_hours")
    overtime_cost_rate = Decimal(values.integer("hourly_rate_cents"))
    multiplier = values.positive("multiplier")
    overtime_cost_operators = Decimal(values.integer("operators"))
    overtime_cost_total = (
        overtime_cost_hours * overtime_cost_rate * multiplier * overtime_cost_operators
    )
    premium = overtime_cost_hours * overtime_cost_rate * (multiplier - 1) * overtime_cost_operators
    return {
        "overtime_cost_cents": ceil(overtime_cost_total),
        "premium_cents": ceil(premium),
        "overtime_cost_usd": v.format_money(ceil(overtime_cost_total)),
    }


@C("seam_length_m thread_ratio quantity:i cone_metres")
def thread_consumption(values: Values) -> dict[str, object]:
    """Thread metres per garment from seam length and stitch density."""
    seam_m = values.positive("seam_length_m")
    ratio_factor = values.positive("thread_ratio")
    qty = Decimal(values.integer("quantity"))
    per_garment = seam_m * ratio_factor
    cones = ceil(per_garment * qty / values.positive("cone_metres"))
    return {
        "thread_per_garment_m": v.quantize(per_garment),
        "total_thread_m": v.quantize(per_garment * qty),
        "cones_required": cones,
    }


@C("marker_length_m fabric_width_m pattern_area_m2 garments_in_marker:i")
def cutting_waste(values: Values) -> dict[str, object]:
    """Marker waste: fabric area laid versus garment pattern area."""
    marker_area = values.positive("marker_length_m") * values.positive("fabric_width_m")
    pattern_area = values.positive("pattern_area_m2") * Decimal(
        values.integer("garments_in_marker")
    )
    if pattern_area > marker_area:
        raise out_of_range("pattern area exceeds marker area")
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
    total_smv = values.positive("total_smv")
    balance_loss_operators = values.positive_int("operators")
    pitch = values.positive("pitch_minutes")
    minutes = values.positive("shift_minutes")
    theoretical = total_smv / balance_loss_operators
    if pitch < theoretical:
        raise out_of_range("pitch cannot beat the theoretical pitch")
    ideal = minutes / theoretical
    actual = minutes / pitch
    return {
        "theoretical_pitch_minutes": v.quantize(theoretical, "0.0001"),
        "ideal_pieces": v.quantize(ideal, "0.01"),
        "actual_pieces": v.quantize(actual, "0.01"),
        "lost_pieces": v.quantize(ideal - actual, "0.01"),
        "balance_efficiency_pct": pct(theoretical, pitch),
    }


@C("machines:i shift_minutes=480 downtime_minutes_per_machine")
def machine_utilisation(values: Values) -> dict[str, object]:
    """Running share of available machine-minutes after downtime."""
    machines = values.positive_int("machines")
    shift = values.positive("shift_minutes")
    downtime = values.decimal("downtime_minutes_per_machine")
    if downtime > shift:
        raise out_of_range("downtime cannot exceed the shift", field="downtime_minutes_per_machine")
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
    changeovers = values.integer("changeovers")
    minutes_each = values.positive("minutes_per_changeover")
    shift = values.positive("shift_minutes")
    pitch = values.positive("pitch_minutes")
    lost = Decimal(changeovers) * minutes_each
    if lost > shift:
        raise out_of_range("changeover minutes exceed the shift", field="changeovers")
    return {
        "lost_minutes": v.quantize(lost, "0.01"),
        "productive_minutes": v.quantize(shift - lost, "0.01"),
        "pieces_lost": v.quantize(lost / pitch, "0.01"),
        "pieces_remaining_capacity": v.quantize((shift - lost) / pitch, "0.01"),
        "loss_pct": pct(lost, shift),
    }


C.models(
    "cut-to-ship|cut_pieces:i shipped_pieces:i allowed_short_bp:bp=100|cut:integer:cut_pieces,"
    "shipped:integer:shipped_pieces,allowed_bp:bp_frac:allowed_short_bp|short=cut - shipped;"
    "short_pct=pct(Decimal(short), Decimal(cut)) if cut else Decimal(0)|within_allowance "
    "excess_shortage Decimal(short) <= Decimal(cut) * allowed_bp|short_pieces=short;"
    "short_pct=short_pct|Shortage between pieces cut and pieces shipped, with verdict..",
    "remnant-usable|remnant_m consumption_m min_piece_m=0.5|remnant:decimal:remnant_m,"
    "consumption:positive:consumption_m,min_piece:decimal:min_piece_m|"
    "remnant_usable_garments=floor(remnant / consumption);leftover=remnant - "
    "remnant_usable_garments * consumption|-|garments=remnant_usable_garments;"
    "leftover_m=v.quantize(leftover);leftover_usable=leftover >= min_piece|Whether a fabric "
    "remnant can still cut whole garments..",
    "bundle-throughput|pitch_minutes bundle_size:i shift_minutes=480 efficiency_bp:bp=10000|"
    "pitch:positive:pitch_minutes,bundle_size:positive_int:bundle_size,"
    "minutes:positive:shift_minutes,efficiency:bp_frac:efficiency_bp|"
    "bundle_throughput_pieces=minutes / pitch * efficiency|-|"
    "pieces_per_shift=v.quantize(bundle_throughput_pieces, '0.01');"
    "bundles_per_shift=v.quantize(bundle_throughput_pieces / bundle_size, '0.01');"
    "minutes_per_bundle=v.quantize(pitch * bundle_size, '0.01')|Bundles and pieces a line "
    "clears per shift at a given pitch..",
    "needle-break-rate|breaks:i pieces:i operator_hours|breaks:integer:breaks,"
    "needle_break_pieces:positive_int:pieces,needle_break_hours:positive:operator_hours|-|"
    "investigate normal breaks * 1000 > needle_break_pieces|"
    "breaks_per_thousand_pieces=v.quantize(Decimal(breaks * 1000) / needle_break_pieces, "
    "'0.0001');breaks_per_operator_hour=v.quantize(Decimal(breaks) / needle_break_hours, "
    "'0.0001');pieces_between_breaks=v.quantize(Decimal(needle_break_pieces) / breaks, '0.01') "
    "if breaks else None|Needle breaks per thousand pieces and per operator hour..",
)

CUTTING_CALCS: tuple[Calc, ...] = C.calcs + SEWING_CALCS + OPERATIONS_CALCS
