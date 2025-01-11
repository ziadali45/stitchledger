"""Cash and penalty arithmetic: accrual caps, cycles, rebates and hedging."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_margin import MARGIN_CALCS
from stitchledger.engine import Calc, Values, ceil, grouped
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("finance")


@C("order_value_cents:i penalty_bp_per_week:bp cap_bp:bp=1000 accrued_cents:i")
def penalty_cap_headroom(values: Values) -> dict[str, object]:
    """Weeks of late penalty left before the contractual cap binds.

    Once the cap binds, further delay costs nothing more in penalty —
    which changes the air-freight decision — so the headroom in both
    cents and whole weeks is the number merchandising needs.
    """
    order_value = Decimal(values.positive_int("order_value_cents"))
    weekly = order_value * values.bp_frac("penalty_bp_per_week")
    cap = order_value * values.bp_frac("cap_bp")
    accrued = Decimal(values.integer("accrued_cents"))
    if accrued < 0 or weekly <= 0:
        raise unusable("out_of_range", "accrued cannot be negative and penalty must be positive")
    headroom = max(cap - accrued, Decimal(0))
    return verdict_payload(
        "cap_reached" if headroom == 0 else "headroom_left",
        weekly_penalty_cents=ceil(weekly),
        cap_cents=ceil(cap),
        headroom_cents=ceil(headroom),
        weeks_to_cap=int(headroom / weekly) if weekly else 0,
    )


@C("order_value_cents:i discount_bp:bp days_early:i holding_cents_per_day:i")
def early_ship_discount(values: Values) -> dict[str, object]:
    """Buyer early-shipment discount against holding finished goods.

    Shipping early earns a discount but saves warehousing and frees the
    cash cycle; the net decides whether pulling a vessel forward pays.
    """
    order_value = Decimal(values.positive_int("order_value_cents"))
    discount = order_value * values.bp_frac("discount_bp")
    days_early = values.positive_int("days_early")
    holding_per_day = Decimal(values.integer("holding_cents_per_day"))
    if holding_per_day < 0:
        raise unusable("out_of_range", "holding cost cannot be negative")
    holding_saved = holding_per_day * days_early
    net = holding_saved - discount
    return verdict_payload(
        "ship_early" if net >= 0 else "hold",
        discount_cents=ceil(discount),
        holding_saved_cents=ceil(holding_saved),
        net_cents=ceil(net),
        net_usd=v.format_money(ceil(net)),
    )


@C("note_cents:i invoice_cents:i deduct_bp:bp")
def debit_note_settlement(values: Values) -> dict[str, object]:
    """Debit-note recovery split between cash and invoice deduction.

    Buyers often deduct part of a debit note from the next invoice and
    wire the rest; the split must still sum to the note, with the
    deduction capped at the invoice value so it cannot go negative.
    """
    note = values.positive_int("note_cents")
    invoice = values.positive_int("invoice_cents")
    deduct_bp = values.bp_frac("deduct_bp")
    if not 0 <= deduct_bp <= 1:
        raise unusable("out_of_range", "deduct_bp must be within 0..10000", field="deduct_bp")
    deduction = min(ceil(Decimal(note) * deduct_bp), invoice)
    return verdict_payload(
        "fully_deducted" if deduction == note else "part_cash",
        deduction_cents=deduction,
        cash_cents=note - deduction,
        invoice_after_cents=invoice - deduction,
    )


@C("order_value_cents:i penalty_bp_per_week:bp cap_bp:bp=1000 weeks:i")
def late_week_projection(values: Values) -> dict[str, object]:
    """Penalty exposure if shipment slips a stated number of weeks.

    Projects cumulative penalty week by week under the cap, so a
    recovery plan can be priced against each week it might save.
    """
    order_value = Decimal(values.positive_int("order_value_cents"))
    weekly_bp = values.bp_frac("penalty_bp_per_week")
    cap = order_value * values.bp_frac("cap_bp")
    weeks = values.positive_int("weeks")
    if weeks > 52:
        raise unusable("out_of_range", "weeks cannot exceed 52", field="weeks")
    schedule = [ceil(min(order_value * weekly_bp * week, cap)) for week in range(1, weeks + 1)]
    return verdict_payload(
        "capped" if Decimal(schedule[-1]) >= cap else "accruing",
        schedule_cents=schedule,
        total_at_final_week_cents=schedule[-1],
        cap_cents=ceil(cap),
        cap_week=next(
            (
                week
                for week, late_week_total in enumerate(schedule, 1)
                if Decimal(late_week_total) >= cap
            ),
            None,
        ),
    )


@C("inventory_days:i receivable_days:i payable_days:i daily_cost_cents:i")
def cash_conversion_cycle(values: Values) -> dict[str, object]:
    """Cash conversion cycle: inventory plus receivable minus payable days.

    The cycle is the days factory cash is trapped between paying for
    fabric and collecting from the buyer; shortening any leg frees the
    same cash as a price increase.
    """
    inventory_days = values.integer("inventory_days")
    receivable_days = values.integer("receivable_days")
    payable_days = values.integer("payable_days")
    daily_cost = Decimal(values.positive_int("daily_cost_cents"))
    if min(inventory_days, receivable_days, payable_days) < 0:
        raise unusable("out_of_range", "cycle days cannot be negative")
    cycle = inventory_days + receivable_days - payable_days
    return verdict_payload(
        "negative_cycle" if cycle < 0 else "funded" if cycle <= 60 else "cash_hungry",
        cycle_days=cycle,
        cash_trapped_cents=ceil(Decimal(max(cycle, 0)) * daily_cost),
    )


@C("old_price_cents:i new_price_cents:i old_quantity:i new_quantity:i")
def price_volume_mix(values: Values) -> dict[str, object]:
    """Revenue change split into price, volume and mix effects.

    The bridge explains a revenue move without hand-waving: price on
    new volume, volume at old price, and the interaction as mix.
    """
    old_price = Decimal(values.positive_int("old_price_cents"))
    new_price = Decimal(values.positive_int("new_price_cents"))
    old_qty = values.positive_int("old_quantity")
    new_qty = values.integer("new_quantity")
    if new_qty < 0:
        raise unusable("out_of_range", "new quantity cannot be negative")
    price_effect = (new_price - old_price) * old_qty
    volume_effect = Decimal(new_qty - old_qty) * old_price
    mix_effect = (new_price - old_price) * Decimal(new_qty - old_qty)
    price_volume_total = price_effect + volume_effect + mix_effect
    return verdict_payload(
        "growth" if price_volume_total > 0 else "decline" if price_volume_total < 0 else "flat",
        price_effect_cents=ceil(price_effect),
        volume_effect_cents=ceil(volume_effect),
        mix_effect_cents=ceil(mix_effect),
        total_change_cents=ceil(price_volume_total),
    )


@C("quantity:i price_cents:i tier_quantity:i rebate_bp:bp next_tier_quantity:i next_rebate_bp:bp")
def rebate_tier(values: Values) -> dict[str, object]:
    """Buyer volume rebate earned and distance to the next tier.

    Rebates are usually retroactive to the first piece, so crossing a
    tier reprices the whole season; the next-tier gap shows whether
    one more order pays for itself.
    """
    rebate_tier_quantity = values.positive_int("quantity")
    price = Decimal(values.positive_int("price_cents"))
    tier_qty = values.positive_int("tier_quantity")
    rebate_bp = values.bp_frac("rebate_bp")
    next_tier_qty = values.positive_int("next_tier_quantity")
    next_rebate_bp = values.bp_frac("next_rebate_bp")
    if next_tier_qty <= tier_qty:
        raise unusable("out_of_range", "next tier must exceed current tier quantity")
    earned_bp = rebate_bp if rebate_tier_quantity >= tier_qty else Decimal(0)
    rebate = Decimal(rebate_tier_quantity) * price * earned_bp
    next_rebate = Decimal(next_tier_qty) * price * next_rebate_bp
    return verdict_payload(
        "tier_earned" if earned_bp else "below_tier",
        rebate_cents=ceil(rebate),
        effective_price_cents=v.quantize(price * (1 - earned_bp), "0.01"),
        pieces_to_next_tier=max(next_tier_qty - rebate_tier_quantity, 0),
        next_tier_rebate_cents=ceil(next_rebate),
    )


@C("exposure_cents:i forward_premium_bp:bp adverse_move_bp:bp")
def hedging_cost(values: Values) -> dict[str, object]:
    """Forward-cover cost against unhedged currency exposure.

    The forward premium is insurance: it is worth paying when the
    adverse move it protects against exceeds the premium, stated as a
    break-even exchange-rate move.
    """
    exposure = Decimal(values.positive_int("exposure_cents"))
    premium_bp = values.bp_frac("forward_premium_bp")
    adverse_bp = values.bp_frac("adverse_move_bp")
    premium = exposure * premium_bp
    unhedged_loss = exposure * adverse_bp
    return verdict_payload(
        "hedge_pays" if unhedged_loss > premium else "stay_unhedged",
        premium_cents=ceil(premium),
        unhedged_loss_cents=ceil(unhedged_loss),
        saving_if_adverse_cents=ceil(unhedged_loss - premium),
        break_even_move_bp=int(premium_bp * 10_000),
    )


CASH_CALCS: tuple[Calc, ...] = C.calcs + MARGIN_CALCS
