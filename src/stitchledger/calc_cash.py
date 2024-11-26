"""Cash and penalty arithmetic: accrual caps, cycles, rebates and hedging."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_margin import MARGIN_CALCS
from stitchledger.engine import Calc, Values, bp_frac, ceil, grouped, i, positive_int
from stitchledger.errors import unusable

C = grouped("finance")


@C("order_value_cents:i penalty_bp_per_week:bp cap_bp:bp=1000 accrued_cents:i")
def penalty_cap_headroom(values: Values) -> dict[str, object]:
    """Weeks of late penalty left before the contractual cap binds.

    Once the cap binds, further delay costs nothing more in penalty —
    which changes the air-freight decision — so the headroom in both
    cents and whole weeks is the number merchandising needs.
    """
    order_value = Decimal(positive_int(values, "order_value_cents"))
    weekly = order_value * bp_frac(values, "penalty_bp_per_week")
    cap = order_value * bp_frac(values, "cap_bp")
    accrued = Decimal(i(values, "accrued_cents"))
    if accrued < 0 or weekly <= 0:
        raise unusable("out_of_range", "accrued cannot be negative and penalty must be positive")
    headroom = max(cap - accrued, Decimal(0))
    return {
        "weekly_penalty_cents": ceil(weekly),
        "cap_cents": ceil(cap),
        "headroom_cents": ceil(headroom),
        "weeks_to_cap": int(headroom / weekly) if weekly else 0,
        "verdict": "cap_reached" if headroom == 0 else "headroom_left",
    }


@C("order_value_cents:i discount_bp:bp days_early:i holding_cents_per_day:i")
def early_ship_discount(values: Values) -> dict[str, object]:
    """Buyer early-shipment discount against holding finished goods.

    Shipping early earns a discount but saves warehousing and frees the
    cash cycle; the net decides whether pulling a vessel forward pays.
    """
    order_value = Decimal(positive_int(values, "order_value_cents"))
    discount = order_value * bp_frac(values, "discount_bp")
    days_early = positive_int(values, "days_early")
    holding_per_day = Decimal(i(values, "holding_cents_per_day"))
    if holding_per_day < 0:
        raise unusable("out_of_range", "holding cost cannot be negative")
    holding_saved = holding_per_day * days_early
    net = holding_saved - discount
    return {
        "discount_cents": ceil(discount),
        "holding_saved_cents": ceil(holding_saved),
        "net_cents": ceil(net),
        "net_usd": v.format_money(ceil(net)),
        "verdict": "ship_early" if net >= 0 else "hold",
    }


@C("note_cents:i invoice_cents:i deduct_bp:bp")
def debit_note_settlement(values: Values) -> dict[str, object]:
    """Debit-note recovery split between cash and invoice deduction.

    Buyers often deduct part of a debit note from the next invoice and
    wire the rest; the split must still sum to the note, with the
    deduction capped at the invoice value so it cannot go negative.
    """
    note = positive_int(values, "note_cents")
    invoice = positive_int(values, "invoice_cents")
    deduct_bp = bp_frac(values, "deduct_bp")
    if not 0 <= deduct_bp <= 1:
        raise unusable("out_of_range", "deduct_bp must be within 0..10000", field="deduct_bp")
    deduction = min(ceil(Decimal(note) * deduct_bp), invoice)
    return {
        "deduction_cents": deduction,
        "cash_cents": note - deduction,
        "invoice_after_cents": invoice - deduction,
        "verdict": "fully_deducted" if deduction == note else "part_cash",
    }


@C("order_value_cents:i penalty_bp_per_week:bp cap_bp:bp=1000 weeks:i")
def late_week_projection(values: Values) -> dict[str, object]:
    """Penalty exposure if shipment slips a stated number of weeks.

    Projects cumulative penalty week by week under the cap, so a
    recovery plan can be priced against each week it might save.
    """
    order_value = Decimal(positive_int(values, "order_value_cents"))
    weekly_bp = bp_frac(values, "penalty_bp_per_week")
    cap = order_value * bp_frac(values, "cap_bp")
    weeks = positive_int(values, "weeks")
    if weeks > 52:
        raise unusable("out_of_range", "weeks cannot exceed 52", field="weeks")
    schedule = [ceil(min(order_value * weekly_bp * week, cap)) for week in range(1, weeks + 1)]
    return {
        "schedule_cents": schedule,
        "total_at_final_week_cents": schedule[-1],
        "cap_cents": ceil(cap),
        "cap_week": next(
            (
                week
                for week, late_week_total in enumerate(schedule, 1)
                if Decimal(late_week_total) >= cap
            ),
            None,
        ),
        "verdict": "capped" if Decimal(schedule[-1]) >= cap else "accruing",
    }


@C("inventory_days:i receivable_days:i payable_days:i daily_cost_cents:i")
def cash_conversion_cycle(values: Values) -> dict[str, object]:
    """Cash conversion cycle: inventory plus receivable minus payable days.

    The cycle is the days factory cash is trapped between paying for
    fabric and collecting from the buyer; shortening any leg frees the
    same cash as a price increase.
    """
    inventory_days = i(values, "inventory_days")
    receivable_days = i(values, "receivable_days")
    payable_days = i(values, "payable_days")
    daily_cost = Decimal(positive_int(values, "daily_cost_cents"))
    if min(inventory_days, receivable_days, payable_days) < 0:
        raise unusable("out_of_range", "cycle days cannot be negative")
    cycle = inventory_days + receivable_days - payable_days
    return {
        "cycle_days": cycle,
        "cash_trapped_cents": ceil(Decimal(max(cycle, 0)) * daily_cost),
        "verdict": "negative_cycle" if cycle < 0 else "funded" if cycle <= 60 else "cash_hungry",
    }


@C("old_price_cents:i new_price_cents:i old_quantity:i new_quantity:i")
def price_volume_mix(values: Values) -> dict[str, object]:
    """Revenue change split into price, volume and mix effects.

    The bridge explains a revenue move without hand-waving: price on
    new volume, volume at old price, and the interaction as mix.
    """
    old_price = Decimal(positive_int(values, "old_price_cents"))
    new_price = Decimal(positive_int(values, "new_price_cents"))
    old_qty = positive_int(values, "old_quantity")
    new_qty = i(values, "new_quantity")
    if new_qty < 0:
        raise unusable("out_of_range", "new quantity cannot be negative")
    price_effect = (new_price - old_price) * old_qty
    volume_effect = Decimal(new_qty - old_qty) * old_price
    mix_effect = (new_price - old_price) * Decimal(new_qty - old_qty)
    price_volume_total = price_effect + volume_effect + mix_effect
    return {
        "price_effect_cents": ceil(price_effect),
        "volume_effect_cents": ceil(volume_effect),
        "mix_effect_cents": ceil(mix_effect),
        "total_change_cents": ceil(price_volume_total),
        "verdict": "growth"
        if price_volume_total > 0
        else "decline"
        if price_volume_total < 0
        else "flat",
    }


@C("quantity:i price_cents:i tier_quantity:i rebate_bp:bp next_tier_quantity:i next_rebate_bp:bp")
def rebate_tier(values: Values) -> dict[str, object]:
    """Buyer volume rebate earned and distance to the next tier.

    Rebates are usually retroactive to the first piece, so crossing a
    tier reprices the whole season; the next-tier gap shows whether
    one more order pays for itself.
    """
    rebate_tier_quantity = positive_int(values, "quantity")
    price = Decimal(positive_int(values, "price_cents"))
    tier_qty = positive_int(values, "tier_quantity")
    rebate_bp = bp_frac(values, "rebate_bp")
    next_tier_qty = positive_int(values, "next_tier_quantity")
    next_rebate_bp = bp_frac(values, "next_rebate_bp")
    if next_tier_qty <= tier_qty:
        raise unusable("out_of_range", "next tier must exceed current tier quantity")
    earned_bp = rebate_bp if rebate_tier_quantity >= tier_qty else Decimal(0)
    rebate = Decimal(rebate_tier_quantity) * price * earned_bp
    next_rebate = Decimal(next_tier_qty) * price * next_rebate_bp
    return {
        "rebate_cents": ceil(rebate),
        "effective_price_cents": v.quantize(price * (1 - earned_bp), "0.01"),
        "pieces_to_next_tier": max(next_tier_qty - rebate_tier_quantity, 0),
        "next_tier_rebate_cents": ceil(next_rebate),
        "verdict": "tier_earned" if earned_bp else "below_tier",
    }


@C("exposure_cents:i forward_premium_bp:bp adverse_move_bp:bp")
def hedging_cost(values: Values) -> dict[str, object]:
    """Forward-cover cost against unhedged currency exposure.

    The forward premium is insurance: it is worth paying when the
    adverse move it protects against exceeds the premium, stated as a
    break-even exchange-rate move.
    """
    exposure = Decimal(positive_int(values, "exposure_cents"))
    premium_bp = bp_frac(values, "forward_premium_bp")
    adverse_bp = bp_frac(values, "adverse_move_bp")
    premium = exposure * premium_bp
    unhedged_loss = exposure * adverse_bp
    return {
        "premium_cents": ceil(premium),
        "unhedged_loss_cents": ceil(unhedged_loss),
        "saving_if_adverse_cents": ceil(unhedged_loss - premium),
        "break_even_move_bp": int(premium_bp * 10_000),
        "verdict": "hedge_pays" if unhedged_loss > premium else "stay_unhedged",
    }


CASH_CALCS: tuple[Calc, ...] = C.calcs + MARGIN_CALCS
