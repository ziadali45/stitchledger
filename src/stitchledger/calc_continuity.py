"""Fabric-continuity arithmetic: roll ends, splices, relaxation, width.

The metres a lay really consumes once roll ends, splice overlaps,
shrinkage compensation and selvedge loss are priced in, instead of
the marker length alone.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("planning")


@C("required_m roll_length_m end_loss_m=1.5")
def roll_end_loss(values: Values) -> dict[str, object]:
    """Rolls needed when each roll loses its end to threading and tails."""
    required = values.positive("required_m")
    roll_length = values.positive("roll_length_m")
    end_loss = values.decimal("end_loss_m")
    if end_loss >= roll_length:
        raise unusable("bad_roll", "end_loss_m must be below roll_length_m")
    usable = roll_length - end_loss
    rolls = ceil(required / usable)
    supplied = usable * rolls
    return verdict_payload(
        "heavy_end_loss" if end_loss / roll_length > Decimal("0.05") else "normal",
        usable_per_roll_m=v.quantize(usable, "0.001"),
        rolls_needed=rolls,
        supplied_usable_m=v.quantize(supplied, "0.001"),
        leftover_m=v.quantize(supplied - required, "0.001"),
        end_loss_total_m=v.quantize(end_loss * rolls, "0.001"),
        loss_share_pct=pct(end_loss * rolls, roll_length * rolls),
    )


@C("lay_length_m plies:i splice_overlap_m=0.3 rolls_per_lay:i=2")
def splice_allowance(values: Values) -> dict[str, object]:
    """Extra fabric splices consume when a lay spans several rolls.

    Each roll change inside a lay overlaps the marker by the splice
    allowance on every ply it touches; the allowance is stated per
    lay and as a share of lay fabric so cutting can price short rolls.
    """
    lay_length = values.positive("lay_length_m")
    plies = values.positive_int("plies")
    overlap = values.decimal("splice_overlap_m")
    rolls = values.positive_int("rolls_per_lay")
    splices = rolls - 1
    allowance = overlap * splices * plies
    lay_fabric = lay_length * plies
    return verdict_payload(
        "splice_heavy" if allowance / lay_fabric > Decimal("0.02") else "normal",
        splices_per_lay=splices,
        allowance_m=v.quantize(allowance, "0.001"),
        lay_fabric_m=v.quantize(lay_fabric, "0.001"),
        total_with_splices_m=v.quantize(lay_fabric + allowance, "0.001"),
        allowance_share_pct=pct(allowance, lay_fabric) if allowance else "0.00",
    )


@C("lot_a_m lot_b_m target_m")
def shade_blend_ratio(values: Values) -> dict[str, object]:
    """Blend two shade lots pro-rata when neither covers the lay alone.

    Spreading the short lot evenly through the lay (alternate plies)
    reads as one shade; exhausting it first reads as a step change
    halfway through the bundle. The ratio states plies per lot in a
    ten-ply repeat.
    """
    lot_a = values.decimal("lot_a_m")
    lot_b = values.decimal("lot_b_m")
    target = values.positive("target_m")
    if lot_a + lot_b < target:
        raise unusable("shortfall", "combined lots cannot cover target_m")
    use_a = min(lot_a, target * lot_a / (lot_a + lot_b)) if lot_a + lot_b else Decimal(0)
    use_b = target - use_a
    share_a = use_a * 100 / target
    plies_a = int((share_a / 10).to_integral_value(rounding="ROUND_HALF_UP"))
    plies_a = max(0, min(10, plies_a))
    return verdict_payload(
        "single_lot" if use_b == 0 or use_a == 0 else "blend_evenly",
        use_lot_a_m=v.quantize(use_a, "0.001"),
        use_lot_b_m=v.quantize(use_b, "0.001"),
        lot_a_share_pct=v.quantize(share_a),
        plies_lot_a_per_10=plies_a,
        plies_lot_b_per_10=10 - plies_a,
    )


@C("required_m shrinkage_bp:bp growth_bp:bp=0")
def fabric_relaxation(values: Values) -> dict[str, object]:
    """Order metres so panels still measure after shrinkage and growth.

    Cut length must survive wash shrinkage; knit growth after
    relaxation works the other way. Net compensation is stated so a
    buyer-approved shrinkage figure is never silently absorbed.
    """
    required = values.positive("required_m")
    shrinkage = values.bp_frac("shrinkage_bp")
    growth = values.bp_frac("growth_bp")
    net = shrinkage - growth
    if net >= 1:
        raise unusable("bad_shrinkage", "net shrinkage must be below 100%")
    order = required / (1 - net)
    return verdict_payload(
        "compensate" if net > 0 else "growth_covers_shrinkage",
        net_compensation_pct=v.quantize(net * 100),
        order_m=v.quantize(order, "0.001"),
        extra_m=v.quantize(order - required, "0.001"),
    )


@C("marker_length_m table_length_m plies:i=50")
def lay_length_optimiser(values: Values) -> dict[str, object]:
    """Lays per table and fabric per lay for a marker on a fixed table.

    A marker longer than the table forces a stepped lay; the waste
    is the table tail each lay leaves empty, stated per lay so a
    shorter marker can be judged against its efficiency loss.
    """
    marker = values.positive("marker_length_m")
    table = values.positive("table_length_m")
    plies = values.positive_int("plies")
    if marker > table:
        steps = ceil(marker / table)
        return verdict_payload(
            "stepped_lay_required",
            lays_per_table=0,
            steps_per_lay=steps,
            table_tail_m=v.quantize(table * steps - marker, "0.001"),
            fabric_per_lay_m=v.quantize(marker * plies, "0.001"),
        )
    lays = int(table / marker)
    tail = table - marker * lays
    return verdict_payload(
        "efficient_table" if tail / table < Decimal("0.05") else "table_tail_waste",
        lays_per_table=lays,
        steps_per_lay=1,
        table_tail_m=v.quantize(tail, "0.001"),
        table_utilisation_pct=pct(marker * lays, table),
        fabric_per_lay_m=v.quantize(marker * plies, "0.001"),
    )


@C("fabric_width_cm marker_width_cm selvedge_cm=2")
def roll_width_utilisation(values: Values) -> dict[str, object]:
    """Usable width after selvedge against the marker actually cut."""
    fabric = values.positive("fabric_width_cm")
    marker = values.positive("marker_width_cm")
    selvedge = values.decimal("selvedge_cm")
    usable = fabric - selvedge * 2
    if usable <= 0:
        raise unusable("bad_width", "selvedge consumes the whole fabric width")
    if marker > usable:
        return verdict_payload(
            "marker_too_wide",
            usable_width_cm=v.quantize(usable, "0.01"),
            shortfall_cm=v.quantize(marker - usable, "0.01"),
            utilisation_pct=pct(marker, usable),
        )
    return verdict_payload(
        "tight_marker" if marker / usable > Decimal("0.95") else "width_waste",
        usable_width_cm=v.quantize(usable, "0.01"),
        waste_width_cm=v.quantize(usable - marker, "0.01"),
        utilisation_pct=pct(marker, usable),
    )


CONTINUITY_CALCS: tuple[Calc, ...] = C.calcs
