"""Fabric-continuity arithmetic: roll ends, splices, relaxation, width.

The metres a lay really consumes once roll ends, splice overlaps,
shrinkage compensation and selvedge loss are priced in, instead of
the marker length alone.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, bp_frac, ceil, d, grouped, pct, positive, positive_int
from stitchledger.errors import unusable

C = grouped("planning")


@C("required_m roll_length_m end_loss_m=1.5")
def roll_end_loss(values: Values) -> dict[str, object]:
    """Rolls needed when each roll loses its end to threading and tails."""
    required = positive(values, "required_m")
    roll_length = positive(values, "roll_length_m")
    end_loss = d(values, "end_loss_m")
    if end_loss >= roll_length:
        raise unusable("bad_roll", "end_loss_m must be below roll_length_m")
    usable = roll_length - end_loss
    rolls = ceil(required / usable)
    supplied = usable * rolls
    return {
        "usable_per_roll_m": v.quantize(usable, "0.001"),
        "rolls_needed": rolls,
        "supplied_usable_m": v.quantize(supplied, "0.001"),
        "leftover_m": v.quantize(supplied - required, "0.001"),
        "end_loss_total_m": v.quantize(end_loss * rolls, "0.001"),
        "loss_share_pct": pct(end_loss * rolls, roll_length * rolls),
        "verdict": "heavy_end_loss" if end_loss / roll_length > Decimal("0.05") else "normal",
    }


@C("lay_length_m plies:i splice_overlap_m=0.3 rolls_per_lay:i=2")
def splice_allowance(values: Values) -> dict[str, object]:
    """Extra fabric splices consume when a lay spans several rolls.

    Each roll change inside a lay overlaps the marker by the splice
    allowance on every ply it touches; the allowance is stated per
    lay and as a share of lay fabric so cutting can price short rolls.
    """
    lay_length = positive(values, "lay_length_m")
    plies = positive_int(values, "plies")
    overlap = d(values, "splice_overlap_m")
    rolls = positive_int(values, "rolls_per_lay")
    splices = rolls - 1
    allowance = overlap * splices * plies
    lay_fabric = lay_length * plies
    return {
        "splices_per_lay": splices,
        "allowance_m": v.quantize(allowance, "0.001"),
        "lay_fabric_m": v.quantize(lay_fabric, "0.001"),
        "total_with_splices_m": v.quantize(lay_fabric + allowance, "0.001"),
        "allowance_share_pct": pct(allowance, lay_fabric) if allowance else "0.00",
        "verdict": "splice_heavy" if allowance / lay_fabric > Decimal("0.02") else "normal",
    }


@C("lot_a_m lot_b_m target_m")
def shade_blend_ratio(values: Values) -> dict[str, object]:
    """Blend two shade lots pro-rata when neither covers the lay alone.

    Spreading the short lot evenly through the lay (alternate plies)
    reads as one shade; exhausting it first reads as a step change
    halfway through the bundle. The ratio states plies per lot in a
    ten-ply repeat.
    """
    lot_a = d(values, "lot_a_m")
    lot_b = d(values, "lot_b_m")
    target = positive(values, "target_m")
    if lot_a + lot_b < target:
        raise unusable("shortfall", "combined lots cannot cover target_m")
    use_a = min(lot_a, target * lot_a / (lot_a + lot_b)) if lot_a + lot_b else Decimal(0)
    use_b = target - use_a
    share_a = use_a * 100 / target
    plies_a = int((share_a / 10).to_integral_value(rounding="ROUND_HALF_UP"))
    plies_a = max(0, min(10, plies_a))
    return {
        "use_lot_a_m": v.quantize(use_a, "0.001"),
        "use_lot_b_m": v.quantize(use_b, "0.001"),
        "lot_a_share_pct": v.quantize(share_a),
        "plies_lot_a_per_10": plies_a,
        "plies_lot_b_per_10": 10 - plies_a,
        "verdict": "single_lot" if use_b == 0 or use_a == 0 else "blend_evenly",
    }


@C("required_m shrinkage_bp:bp growth_bp:bp=0")
def fabric_relaxation(values: Values) -> dict[str, object]:
    """Order metres so panels still measure after shrinkage and growth.

    Cut length must survive wash shrinkage; knit growth after
    relaxation works the other way. Net compensation is stated so a
    buyer-approved shrinkage figure is never silently absorbed.
    """
    required = positive(values, "required_m")
    shrinkage = bp_frac(values, "shrinkage_bp")
    growth = bp_frac(values, "growth_bp")
    net = shrinkage - growth
    if net >= 1:
        raise unusable("bad_shrinkage", "net shrinkage must be below 100%")
    order = required / (1 - net)
    return {
        "net_compensation_pct": v.quantize(net * 100),
        "order_m": v.quantize(order, "0.001"),
        "extra_m": v.quantize(order - required, "0.001"),
        "verdict": "compensate" if net > 0 else "growth_covers_shrinkage",
    }


@C("marker_length_m table_length_m plies:i=50")
def lay_length_optimiser(values: Values) -> dict[str, object]:
    """Lays per table and fabric per lay for a marker on a fixed table.

    A marker longer than the table forces a stepped lay; the waste
    is the table tail each lay leaves empty, stated per lay so a
    shorter marker can be judged against its efficiency loss.
    """
    marker = positive(values, "marker_length_m")
    table = positive(values, "table_length_m")
    plies = positive_int(values, "plies")
    if marker > table:
        steps = ceil(marker / table)
        return {
            "lays_per_table": 0,
            "steps_per_lay": steps,
            "table_tail_m": v.quantize(table * steps - marker, "0.001"),
            "fabric_per_lay_m": v.quantize(marker * plies, "0.001"),
            "verdict": "stepped_lay_required",
        }
    lays = int(table / marker)
    tail = table - marker * lays
    return {
        "lays_per_table": lays,
        "steps_per_lay": 1,
        "table_tail_m": v.quantize(tail, "0.001"),
        "table_utilisation_pct": pct(marker * lays, table),
        "fabric_per_lay_m": v.quantize(marker * plies, "0.001"),
        "verdict": "efficient_table" if tail / table < Decimal("0.05") else "table_tail_waste",
    }


@C("fabric_width_cm marker_width_cm selvedge_cm=2")
def roll_width_utilisation(values: Values) -> dict[str, object]:
    """Usable width after selvedge against the marker actually cut."""
    fabric = positive(values, "fabric_width_cm")
    marker = positive(values, "marker_width_cm")
    selvedge = d(values, "selvedge_cm")
    usable = fabric - selvedge * 2
    if usable <= 0:
        raise unusable("bad_width", "selvedge consumes the whole fabric width")
    if marker > usable:
        return {
            "usable_width_cm": v.quantize(usable, "0.01"),
            "shortfall_cm": v.quantize(marker - usable, "0.01"),
            "utilisation_pct": pct(marker, usable),
            "verdict": "marker_too_wide",
        }
    return {
        "usable_width_cm": v.quantize(usable, "0.01"),
        "waste_width_cm": v.quantize(usable - marker, "0.01"),
        "utilisation_pct": pct(marker, usable),
        "verdict": "tight_marker" if marker / usable > Decimal("0.95") else "width_waste",
    }


CONTINUITY_CALCS: tuple[Calc, ...] = C.calcs
