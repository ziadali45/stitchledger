"""Cash and penalty arithmetic: accrual caps, cycles, rebates and hedging."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, bp_frac, ceil, grouped, i, pct, positive, positive_int
from stitchledger.errors import unusable

C = grouped("finance")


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
            (week for week, total in enumerate(schedule, 1) if Decimal(total) >= cap), None
        ),
        "verdict": "capped" if Decimal(schedule[-1]) >= cap else "accruing",
    }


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
    total = price_effect + volume_effect + mix_effect
    return {
        "price_effect_cents": ceil(price_effect),
        "volume_effect_cents": ceil(volume_effect),
        "mix_effect_cents": ceil(mix_effect),
        "total_change_cents": ceil(total),
        "verdict": "growth" if total > 0 else "decline" if total < 0 else "flat",
    }


def rebate_tier(values: Values) -> dict[str, object]:
    """Buyer volume rebate earned and distance to the next tier.

    Rebates are usually retroactive to the first piece, so crossing a
    tier reprices the whole season; the next-tier gap shows whether
    one more order pays for itself.
    """
    quantity = positive_int(values, "quantity")
    price = Decimal(positive_int(values, "price_cents"))
    tier_qty = positive_int(values, "tier_quantity")
    rebate_bp = bp_frac(values, "rebate_bp")
    next_tier_qty = positive_int(values, "next_tier_quantity")
    next_rebate_bp = bp_frac(values, "next_rebate_bp")
    if next_tier_qty <= tier_qty:
        raise unusable("out_of_range", "next tier must exceed current tier quantity")
    earned_bp = rebate_bp if quantity >= tier_qty else Decimal(0)
    rebate = Decimal(quantity) * price * earned_bp
    next_rebate = Decimal(next_tier_qty) * price * next_rebate_bp
    return {
        "rebate_cents": ceil(rebate),
        "effective_price_cents": v.quantize(price * (1 - earned_bp), "0.01"),
        "pieces_to_next_tier": max(next_tier_qty - quantity, 0),
        "next_tier_rebate_cents": ceil(next_rebate),
        "verdict": "tier_earned" if earned_bp else "below_tier",
    }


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


def subcontract_vs_inhouse(values: Values) -> dict[str, object]:
    """Subcontract rate against in-house minute cost for one process.

    In-house cost is SMV times cost per minute at stated efficiency;
    the vendor wins only below that, after transport both ways.
    """
    vendor_rate = Decimal(positive_int(values, "vendor_rate_cents"))
    smv = positive(values, "smv_minutes")
    cpm = Decimal(positive_int(values, "cost_cents_per_minute"))
    efficiency_bp = bp_frac(values, "efficiency_bp")
    transport = Decimal(i(values, "transport_cents_per_piece"))
    if not 0 < efficiency_bp <= 1 or transport < 0:
        raise unusable("out_of_range", "efficiency must be within 1..10000bp")
    inhouse = smv * cpm / efficiency_bp
    vendor_total = vendor_rate + transport
    return {
        "inhouse_cents_per_piece": v.quantize(inhouse, "0.01"),
        "vendor_total_cents": ceil(vendor_total),
        "saving_cents_per_piece": v.quantize(inhouse - vendor_total, "0.01"),
        "verdict": "subcontract" if vendor_total < inhouse else "keep_inhouse",
    }


def vendor_reject_cost(values: Values) -> dict[str, object]:
    """Effective vendor cost per accepted piece after rejects.

    Rejected pieces still consumed fabric and handling; spreading the
    total spend over accepted pieces shows the true rate.
    """
    sent = positive_int(values, "sent")
    rejected = i(values, "rejected")
    rate = Decimal(positive_int(values, "rate_cents_per_piece"))
    fabric_cents = Decimal(i(values, "fabric_cents_per_piece"))
    if not 0 <= rejected < sent or fabric_cents < 0:
        raise unusable("out_of_range", "rejected must be below sent quantity")
    accepted = sent - rejected
    total = Decimal(accepted) * rate + Decimal(rejected) * fabric_cents
    return {
        "accepted": accepted,
        "reject_rate_pct": pct(Decimal(rejected), Decimal(sent)),
        "total_cents": ceil(total),
        "effective_cents_per_accepted": v.quantize(total / accepted, "0.01"),
        "verdict": "acceptable" if rejected * 20 <= sent else "rejects_high",
    }


def buyer_credit_limit(values: Values) -> dict[str, object]:
    """Credit limit from buyer payment history and order exposure.

    The limit is the lower of a multiple of average monthly payments
    and a share of the open order book, reduced when payments run
    late; one big order cannot inflate its own limit.
    """
    avg_monthly = Decimal(positive_int(values, "avg_monthly_paid_cents"))
    open_orders = Decimal(positive_int(values, "open_order_cents"))
    late_bp = bp_frac(values, "late_payment_bp")
    multiple = positive(values, "limit_multiple")
    history_cap = avg_monthly * multiple
    book_cap = open_orders / 2
    base = min(history_cap, book_cap)
    limit = base * (1 - late_bp)
    return {
        "history_cap_cents": ceil(history_cap),
        "book_cap_cents": ceil(book_cap),
        "credit_limit_cents": ceil(limit),
        "binding": "payment_history" if history_cap <= book_cap else "order_book",
        "verdict": "limit_set",
    }


def profit_sensitivity(values: Values) -> dict[str, object]:
    """Margin sensitivity to fabric price and efficiency moves.

    Fabric and labour are the two costs that move after quoting; the
    table states margin under each adverse move alone and combined,
    so the quote carries its own stress test.
    """
    price = Decimal(positive_int(values, "price_cents"))
    fabric = Decimal(positive_int(values, "fabric_cents"))
    labour = Decimal(positive_int(values, "labour_cents"))
    other = Decimal(i(values, "other_cents"))
    fabric_rise_bp = bp_frac(values, "fabric_rise_bp")
    efficiency_drop_bp = bp_frac(values, "efficiency_drop_bp")
    if other < 0 or efficiency_drop_bp >= 1:
        raise unusable("out_of_range", "other cost >= 0, efficiency drop < 10000bp")
    base_cost = fabric + labour + other
    fabric_cost = fabric * (1 + fabric_rise_bp) + labour + other
    labour_cost = fabric + labour / (1 - efficiency_drop_bp) + other
    combined = fabric * (1 + fabric_rise_bp) + labour / (1 - efficiency_drop_bp) + other

    def margin_pct(cost: Decimal) -> Decimal:
        return v.quantize((price - cost) / price * 100, "0.01")

    return {
        "base_margin_pct": margin_pct(base_cost),
        "fabric_rise_margin_pct": margin_pct(fabric_cost),
        "efficiency_drop_margin_pct": margin_pct(labour_cost),
        "combined_margin_pct": margin_pct(combined),
        "verdict": "resilient" if combined < price else "loss_under_stress",
    }


def contribution_per_minute(values: Values) -> dict[str, object]:
    """Contribution per SMV minute: which orders deserve line time.

    Margin per garment misleads when SMV differs; contribution per
    standard minute ranks orders by what a scarce line minute earns.
    """
    price = Decimal(positive_int(values, "price_cents"))
    variable = Decimal(positive_int(values, "variable_cost_cents"))
    smv = positive(values, "smv_minutes")
    fixed_per_day = Decimal(i(values, "fixed_cost_cents_per_day"))
    if fixed_per_day < 0:
        raise unusable("out_of_range", "fixed cost cannot be negative")
    contribution = price - variable
    per_minute = contribution / smv
    break_even_minutes = ceil(fixed_per_day / per_minute) if per_minute > 0 else None
    return {
        "contribution_cents": ceil(contribution),
        "contribution_per_minute_cents": v.quantize(per_minute, "0.01"),
        "break_even_minutes_per_day": break_even_minutes,
        "verdict": "contributing" if contribution > 0 else "loss_making",
    }


def margin_of_safety(values: Values) -> dict[str, object]:
    """How far sales can fall before the factory breaks even.

    Margin of safety in pieces and percent turns break-even from a
    point into a buffer merchandising can watch order by order.
    """
    actual = positive_int(values, "actual_pieces")
    break_even = positive_int(values, "break_even_pieces")
    price = Decimal(positive_int(values, "price_cents"))
    buffer = actual - break_even
    return {
        "buffer_pieces": buffer,
        "buffer_pct": pct(Decimal(buffer), Decimal(actual)),
        "buffer_revenue_cents": ceil(Decimal(buffer) * price),
        "verdict": "safe" if buffer > 0 else "below_break_even",
    }


CASH_CALCS: tuple[Calc, ...] = (
    C(
        "penalty-cap-headroom",
        "order_value_cents:int penalty_bp_per_week:bp cap_bp:bp=1000 accrued_cents:int",
        penalty_cap_headroom,
    ),
    C(
        "early-ship-discount",
        "order_value_cents:int discount_bp:bp days_early:int holding_cents_per_day:int",
        early_ship_discount,
    ),
    C(
        "debit-note-settlement",
        "note_cents:int invoice_cents:int deduct_bp:bp",
        debit_note_settlement,
    ),
    C(
        "late-week-projection",
        "order_value_cents:int penalty_bp_per_week:bp cap_bp:bp=1000 weeks:int",
        late_week_projection,
    ),
    C(
        "cash-conversion-cycle",
        "inventory_days:int receivable_days:int payable_days:int daily_cost_cents:int",
        cash_conversion_cycle,
    ),
    C(
        "price-volume-mix",
        "old_price_cents:int new_price_cents:int old_quantity:int new_quantity:int",
        price_volume_mix,
    ),
    C(
        "rebate-tier",
        "quantity:int price_cents:int tier_quantity:int rebate_bp:bp "
        "next_tier_quantity:int next_rebate_bp:bp",
        rebate_tier,
    ),
    C("hedging-cost", "exposure_cents:int forward_premium_bp:bp adverse_move_bp:bp", hedging_cost),
    C(
        "subcontract-vs-inhouse",
        "vendor_rate_cents:int smv_minutes cost_cents_per_minute:int "
        "efficiency_bp:bp transport_cents_per_piece:int=0",
        subcontract_vs_inhouse,
    ),
    C(
        "vendor-reject-cost",
        "sent:int rejected:int rate_cents_per_piece:int fabric_cents_per_piece:int=0",
        vendor_reject_cost,
    ),
    C(
        "buyer-credit-limit",
        "avg_monthly_paid_cents:int open_order_cents:int late_payment_bp:bp "
        "limit_multiple:decimal=2",
        buyer_credit_limit,
    ),
    C(
        "profit-sensitivity",
        "price_cents:int fabric_cents:int labour_cents:int other_cents:int=0 "
        "fabric_rise_bp:bp efficiency_drop_bp:bp",
        profit_sensitivity,
    ),
    C(
        "contribution-per-minute",
        "price_cents:int variable_cost_cents:int smv_minutes fixed_cost_cents_per_day:int=0",
        contribution_per_minute,
    ),
    C(
        "margin-of-safety",
        "actual_pieces:int break_even_pieces:int price_cents:int",
        margin_of_safety,
    ),
)
