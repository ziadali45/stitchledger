"""Cutting-stock board over the pure roll planner.

The solver in domain_cutting_stock is pure: candidates in, plan
out. This board is the ledger side -- free metres per inspected
roll net of reservations, then the plan rendered as a verdict
payload for the cutting room."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.domain_cutting_stock_analysis import cutting_stock_analysis
from stitchledger.domain_cutting_stock_pooled import parse_pooled_orders
from stitchledger.domain_cutting_stock_pooled_simulation import pooled_cutting_simulation
from stitchledger.errors import out_of_range
from stitchledger.render import BoardResult
from stitchledger.store import Session, row_decimal


def cutting_stock_plan(
    session: Session,
    *,
    fabric_code: str,
    colour: str,
    lay_length_m: str,
    lays_required: int,
    end_loss_m: str = "0",
    min_remnant_m: str = "0",
    pooled: bool = False,
    pooled_orders: str = "",
    remnant_value_per_m: str = "0",
) -> BoardResult:
    """Plan lays from free rolls of one fabric and colour.

    Shade lots are named per roll in the plan rather than filtered
    away: a plan spanning lots is visible as such, and the verdict
    flags stranded remnants above one lay length in total, which is
    fabric bought for this order that no further lay can use. The
    analysis states waste and utilisation per lay, the greedy gap
    where exact search can certify it, and the remnants generated;
    a positive min_remnant_m adds a simulation refusing remnants
    below that size. ``pooled`` adds a multi-order simulation over
    the same rolls: pooled_orders states each order as
    CODE:LAY_MxLAYS sharing this fabric and colour, planned jointly
    against siloed per-order cutting, with reusable remnants valued
    at remnant_value_per_m. Neither changes the verdict or writes.
    """
    lay_length = v.decimal_range(lay_length_m, "lay_length_m", "0", "100000")
    end_loss = v.decimal_range(end_loss_m, "end_loss_m", "0", "1000", allow_zero=True)
    min_remnant = v.decimal_range(min_remnant_m, "min_remnant_m", "0", "100000", allow_zero=True)
    remnant_value = v.decimal_range(
        remnant_value_per_m, "remnant_value_per_m", "0", "100000", allow_zero=True
    )
    if lays_required <= 0:
        raise out_of_range("lays_required must be positive", field="lays_required")
    if pooled and not pooled_orders:
        raise out_of_range("pooled needs pooled_orders", field="pooled_orders")
    if not pooled and (pooled_orders or remnant_value):
        raise out_of_range("pooled_orders and remnant_value_per_m need pooled", field="pooled")
    roll_rows = session.fetchall(
        "SELECT fr.code, fr.shade_lot,"
        " dec_sub(fr.inspected_m, COALESCE(dec_sum(CASE WHEN r.status IN ('held','issued')"
        "   THEN r.metres ELSE '0' END), '0')) AS free_m"
        " FROM fabric_rolls fr LEFT JOIN reservations r ON r.roll_id = fr.id"
        " WHERE fr.fabric_code = ? AND fr.colour = ?"
        "   AND fr.status IN ('inspected', 'reserved')"
        " GROUP BY fr.id ORDER BY fr.code",
        (fabric_code, colour),
    )
    candidates = [
        (str(row["code"]), str(row["shade_lot"]), row_decimal(row, "free_m"))
        for row in roll_rows
        if row_decimal(row, "free_m") > 0
    ]
    analysis = cutting_stock_analysis(candidates, lay_length, lays_required, end_loss, min_remnant)
    plan = analysis.plan
    shade_lots = sorted({cut.shade_lot for cut in plan.cuts})
    if plan.shortfall_lays:
        verdict = "shortfall"
    elif plan.stranded_m > plan.effective_lay_m:
        verdict = "fragmented_remnants"
    else:
        verdict = "covered"
    payload: dict[str, object] = {
        "fabric_code": fabric_code,
        "colour": colour,
        "lay_length_m": str(lay_length),
        "end_loss_m": str(end_loss),
        "min_remnant_m": str(min_remnant),
        "effective_lay_m": str(plan.effective_lay_m),
        "lays_required": lays_required,
        "lays_planned": plan.lays_planned,
        "shortfall_lays": plan.shortfall_lays,
        "candidate_rolls": len(candidates),
        "rolls_opened": len(plan.cuts),
        "shade_lots": shade_lots,
        "multi_lot": len(shade_lots) > 1,
        "method": plan.method,
        "used_m": str(plan.used_m),
        "stranded_m": str(plan.stranded_m),
        "reusable_m": str(plan.reusable_m),
        "free_m": str(sum((free for _code, _shade, free in candidates), Decimal(0))),
        "rolls": [cut.payload(plan.effective_lay_m) for cut in plan.cuts],
        "analysis": analysis.payload(),
    }
    if analysis.simulation is not None:
        payload["min_remnant_simulation"] = analysis.simulation.payload()
    if pooled:
        payload["pooled_simulation"] = pooled_cutting_simulation(
            candidates, parse_pooled_orders(pooled_orders), end_loss, remnant_value
        ).payload()
    return verdict, payload
