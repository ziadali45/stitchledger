"""Costing sensitivity for the existing ``style cost`` leaf.

The rollup answers what a garment costs at stated inputs; quoting
needs to know which input can break that answer.  This module is the
``--sensitivity`` mode of that same leaf, not a new command: it takes
the rollup's own components and varies one driver at a time
(fabric price, SMV, efficiency, FX) in a tornado ranking, then solves
break-even exactly in Decimal -- the price that covers cost, the
price that covers cost at a target margin, and, at a stated price,
how far each driver may move before margin reaches zero.

Semantics, stated once so every figure reconciles:

* Material (fabric plus other BOM lines) is foreign-currency cents
  converted at ``fx_rate``; labour is local.  At ``fx_rate=1`` and
  100% efficiency the base total is the rollup total.
* Labour is ``smv * rate / efficiency``: SMV is standard minutes, so
  a line below standard efficiency pays more minutes per garment.
* Overhead applies to material plus labour, as in the rollup.
* A shock is relative (``shock_bp`` of the driver).  Efficiency is
  capped at 100%: a plus shock past standard is reported capped,
  never silently clamped without saying so.
* Break-even prices in whole cents round up, so the solved price
  never loses money to rounding; exact values ride alongside.

Nothing here writes: the mode reads the style and its BOM through
the rollup and answers.
"""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.domain_orders import style_cost_rollup
from stitchledger.errors import out_of_range
from stitchledger.render import Payload
from stitchledger.store import Session

DRIVERS = ("fabric_price", "smv", "efficiency", "fx")


def _amount(value: object, field: str, *, positive: bool = False) -> Decimal:
    result = v.parse_decimal(value, field)
    if result < 0 or (positive and result == 0):
        bound = "positive" if positive else "non-negative"
        raise out_of_range(f"{field} must be {bound}, got {result}", field=field)
    return result


def _bp(value: object, field: str, low: int, high: int) -> int:
    result = v.parse_int(value, field)
    if not low <= result <= high:
        raise out_of_range(
            f"{field} must be between {low} and {high} bp, got {result}", field=field
        )
    return result


def _total(
    fabric: Decimal,
    other: Decimal,
    smv: Decimal,
    rate: Decimal,
    efficiency: Decimal,
    fx: Decimal,
    overhead: Decimal,
) -> Decimal:
    material = (fabric + other) * fx
    labour = smv * rate / efficiency
    return (material + labour) * (1 + overhead)


def _cents(value: Decimal) -> str:
    return str(v.quantize(value))


def _exact(value: Decimal) -> str:
    return str(v.quantize(value, "0.0001"))


def _ceil_cents(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def _pct(part: Decimal, whole: Decimal) -> str:
    return str(v.quantize(part / whole * 100)) if whole else "0.00"


def _rise_bp(solved: Decimal | None, base: Decimal) -> str | None:
    if solved is None or not base:
        return None
    return str(v.quantize((solved / base - 1) * 10_000))


def cost_sensitivity(
    *,
    fabric_cents: object,
    other_material_cents: object,
    smv_minutes: object,
    labour_rate_cents_per_minute: object,
    overhead_bp: object = 1000,
    efficiency_bp: object = 10_000,
    fx_rate: object = 1,
    shock_bp: object = 1000,
    price_cents: object = None,
    target_margin_bp: object = 0,
) -> Payload:
    """Tornado ranking plus exact break-even for one garment cost.

    Components are per-garment cents (material before FX conversion).
    ``price_cents`` is optional: without it the break-even price is
    still solved, but driver headroom at a price cannot be stated
    and those fields are ``None`` rather than invented.
    """
    fabric = _amount(fabric_cents, "fabric_cents")
    other = _amount(other_material_cents, "other_material_cents")
    smv = _amount(smv_minutes, "smv_minutes", positive=True)
    rate = _amount(labour_rate_cents_per_minute, "labour_rate_cents_per_minute")
    overhead = Decimal(_bp(overhead_bp, "overhead_bp", 0, 10_000)) / 10_000
    efficiency_bp_value = _bp(efficiency_bp, "efficiency_bp", 1, 10_000)
    efficiency = Decimal(efficiency_bp_value) / 10_000
    fx = _amount(fx_rate, "fx_rate", positive=True)
    shock = Decimal(_bp(shock_bp, "shock_bp", 1, 9_999)) / 10_000
    margin_bp = _bp(target_margin_bp, "target_margin_bp", 0, 9_999)
    price = None if price_cents is None else _amount(price_cents, "price_cents", positive=True)

    base = _total(fabric, other, smv, rate, efficiency, fx, overhead)
    if base <= 0:
        raise out_of_range("cost components must total more than zero", field="fabric_cents")

    def varied(driver: str, factor: Decimal) -> tuple[Decimal, bool]:
        f, s, e, x = fabric, smv, efficiency, fx
        capped = False
        if driver == "fabric_price":
            f = fabric * factor
        elif driver == "smv":
            s = smv * factor
        elif driver == "efficiency":
            e = efficiency * factor
            if e > 1:
                e, capped = Decimal(1), True
        else:
            x = fx * factor
        return _total(f, other, s, rate, e, x, overhead), capped

    rows: list[tuple[Decimal, Payload]] = []
    for driver in DRIVERS:
        minus, minus_capped = varied(driver, 1 - shock)
        plus, plus_capped = varied(driver, 1 + shock)
        swing = abs(plus - minus)
        worst = max(minus, plus)
        rows.append(
            (
                swing,
                {
                    "driver": driver,
                    "minus_total_cents": _cents(minus),
                    "plus_total_cents": _cents(plus),
                    "swing_cents": _cents(swing),
                    "swing_pct_of_base": _pct(swing, base),
                    "worst_total_cents": _cents(worst),
                    "margin_at_worst_pct": _pct(price - worst, price) if price else None,
                    "capped": minus_capped or plus_capped,
                },
            )
        )
    rows.sort(key=lambda item: (-item[0], str(item[1]["driver"])))
    tornado: list[Payload] = []
    for rank, (_swing, row) in enumerate(rows, start=1):
        tornado.append({"rank": rank, **row})

    target_price_exact = base / (1 - Decimal(margin_bp) / 10_000)
    break_even: Payload = {
        "break_even_price_cents": _ceil_cents(base),
        "break_even_price_exact_cents": _exact(base),
        "break_even_price_usd": v.format_money(_ceil_cents(base)),
        "target_margin_bp": margin_bp,
        "target_margin_price_cents": _ceil_cents(target_price_exact),
        "target_margin_price_exact_cents": _exact(target_price_exact),
        "price_cents": _cents(price) if price else None,
        "price_margin_pct": _pct(price - base, price) if price else None,
        "headroom_cents": _cents(price - base) if price else None,
        "below_break_even": bool(price is not None and price < base),
        "max_fabric_price_rise_bp": None,
        "max_smv_minutes": None,
        "max_smv_rise_bp": None,
        "min_efficiency_bp": None,
        "efficiency_feasible": None,
        "max_fx_rate": None,
        "max_fx_rise_bp": None,
    }
    if price is not None:
        # Solve each driver alone against the price: the pre-overhead
        # budget is price / (1 + overhead); material and labour split it.
        budget = price / (1 + overhead)
        material = (fabric + other) * fx
        labour = smv * rate / efficiency
        if fabric > 0:
            fabric_max = (budget - labour) / fx - other
            if fabric_max > 0:
                break_even["max_fabric_price_rise_bp"] = _rise_bp(fabric_max, fabric)
        if rate > 0 and budget > material:
            smv_max = (budget - material) * efficiency / rate
            break_even["max_smv_minutes"] = _exact(smv_max)
            break_even["max_smv_rise_bp"] = _rise_bp(smv_max, smv)
        if rate > 0 and budget > material:
            efficiency_min = smv * rate / (budget - material)
            break_even["min_efficiency_bp"] = str(v.quantize(efficiency_min * 10_000))
            break_even["efficiency_feasible"] = efficiency_min <= 1
        if fabric + other > 0 and budget > labour:
            fx_max = (budget - labour) / (fabric + other)
            break_even["max_fx_rate"] = _exact(fx_max)
            break_even["max_fx_rise_bp"] = _rise_bp(fx_max, fx)

    worst_overall = max(Decimal(str(row["worst_total_cents"])) for row in tornado)
    resilient = None if price is None else worst_overall <= price
    return {
        "base_total_cents": _cents(base),
        "base_total_exact_cents": _exact(base),
        "base_total_usd": v.format_money(_ceil_cents(base)),
        "fabric_cents": _cents(fabric),
        "other_material_cents": _cents(other),
        "smv_minutes": _exact(smv),
        "labour_cents": _cents(smv * rate / efficiency),
        "efficiency_bp": efficiency_bp_value,
        "fx_rate": _exact(fx),
        "shock_bp": int(shock * 10_000),
        "tornado": tornado,
        "binding_driver": tornado[0]["driver"],
        "worst_shocked_total_cents": _cents(worst_overall),
        "break_even": break_even,
        "resilient": resilient,
        "verdict": "unpriced" if price is None else "resilient" if resilient else "exposed",
    }


def style_cost_sensitivity(
    session: Session,
    style_id: int,
    *,
    labour_rate_cents_per_minute: object,
    overhead_bp: object = 1000,
    price_cents: object = None,
    efficiency_bp: object = 10_000,
    fx_rate: object = 1,
    shock_bp: object = 1000,
    target_margin_bp: object = 0,
) -> Payload:
    """Sensitivity mode over the rollup's own BOM components.

    Components are the rollup row cents, so the base reconciles to
    ``style cost`` at fx 1 and full efficiency.  Without a stated
    price the style target cost is the ceiling judged against, and
    ``price_basis`` says so; with neither, headroom stays unstated.
    """
    rollup = style_cost_rollup(
        session,
        style_id,
        labour_rate_cents_per_minute=labour_rate_cents_per_minute,
        overhead_bp=overhead_bp,
    )
    fabric = Decimal(0)
    other = Decimal(0)
    rollup_rows = rollup["rows"]
    assert isinstance(rollup_rows, list)
    for row in rollup_rows:
        if row["item_kind"] == "fabric":
            fabric += Decimal(str(row["cost_cents"]))
        else:
            other += Decimal(str(row["cost_cents"]))
    target = rollup["target_cost_cents"]
    if price_cents is not None:
        price, basis = price_cents, "stated"
    elif isinstance(target, int) and target > 0:
        price, basis = target, "target_cost"
    else:
        price, basis = None, None
    result = cost_sensitivity(
        fabric_cents=fabric,
        other_material_cents=other,
        smv_minutes=Decimal(str(rollup["smv_minutes"])),
        labour_rate_cents_per_minute=labour_rate_cents_per_minute,
        overhead_bp=overhead_bp,
        efficiency_bp=efficiency_bp,
        fx_rate=fx_rate,
        shock_bp=shock_bp,
        price_cents=price,
        target_margin_bp=target_margin_bp,
    )
    return {
        "style": rollup["style"],
        "mode": "sensitivity",
        "price_basis": basis,
        "rollup_total_cost_cents": rollup["total_cost_cents"],
        **result,
    }


def style_cost(
    session: Session,
    style_id: int,
    *,
    labour_rate_cents_per_minute: object,
    overhead_bp: object = 1000,
    sensitivity: bool = False,
    price_cents: object = None,
    efficiency_bp: object = 10_000,
    fx_rate: object = 1,
    shock_bp: object = 1000,
    target_margin_bp: object = 0,
) -> Payload:
    """The ``style cost`` leaf: rollup, or its sensitivity mode.

    Sensitivity-only inputs without the mode refuse instead of being
    silently ignored, so a mistyped flag cannot quote the base cost
    as if it had been stress-tested.
    """
    if not sensitivity:
        stated = price_cents is not None or target_margin_bp not in (0, "0", None)
        stated = stated or efficiency_bp not in (10_000, "10000")
        stated = stated or fx_rate not in (1, "1", "1.0")
        stated = stated or shock_bp not in (1000, "1000")
        if stated:
            raise out_of_range(
                "sensitivity inputs require the sensitivity mode", field="sensitivity"
            )
        return style_cost_rollup(
            session,
            style_id,
            labour_rate_cents_per_minute=labour_rate_cents_per_minute,
            overhead_bp=overhead_bp,
        )
    return style_cost_sensitivity(
        session,
        style_id,
        labour_rate_cents_per_minute=labour_rate_cents_per_minute,
        overhead_bp=overhead_bp,
        price_cents=price_cents,
        efficiency_bp=efficiency_bp,
        fx_rate=fx_rate,
        shock_bp=shock_bp,
        target_margin_bp=target_margin_bp,
    )
