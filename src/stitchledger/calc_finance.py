"""Costing arithmetic in exact cents and Decimal quantities."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    ceil,
    d,
    grouped,
    i,
    pct,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("finance")

from stitchledger.calc_trade import TRADE_CALCS  # noqa: E402


def garment_cost(values: Values) -> dict[str, object]:
    """Full FOB cost per garment from fabric, trims, labour and overhead."""
    fabric = d(values, "consumption_m") * Decimal(i(values, "fabric_price_cents_per_m"))
    fabric *= 1 + bp_frac(values, "wastage_bp")
    trims = Decimal(i(values, "trims_cents"))
    labour = d(values, "smv_minutes") * Decimal(i(values, "labour_rate_cents_per_minute"))
    subtotal = fabric + trims + labour
    overhead = subtotal * bp_frac(values, "overhead_bp")
    total = subtotal + overhead
    return {
        "fabric_cents": ceil(fabric),
        "trims_cents": int(trims),
        "labour_cents": ceil(labour),
        "overhead_cents": ceil(overhead),
        "total_cost_cents": ceil(total),
        "total_cost_usd": v.format_money(ceil(total)),
        "fabric_share_pct": pct(fabric, total) if total else Decimal(0),
    }


def cmt_vs_fob(values: Values) -> dict[str, object]:
    """Compare CMT charge against full-package margin on the same order."""
    qty = Decimal(i(values, "quantity"))
    cmt = Decimal(i(values, "cmt_cents")) * qty
    fob_revenue = Decimal(i(values, "fob_price_cents")) * qty
    fob_cost = Decimal(i(values, "fob_cost_cents")) * qty
    return {
        "cmt_revenue_cents": int(cmt),
        "fob_revenue_cents": int(fob_revenue),
        "fob_margin_cents": int(fob_revenue - fob_cost),
        "fob_margin_pct": pct(fob_revenue - fob_cost, fob_revenue) if fob_revenue else Decimal(0),
        "better": "fob" if fob_revenue - fob_cost > cmt else "cmt",
    }


def margin(values: Values) -> dict[str, object]:
    """Margin and markup percent."""
    price = Decimal(positive_int(values, "price_cents"))
    cost = Decimal(i(values, "cost_cents"))
    return {
        "margin_cents": int(price - cost),
        "margin_pct": pct(price - cost, price),
        "markup_pct": pct(price - cost, cost) if cost else Decimal(0),
    }


def target_price(values: Values) -> dict[str, object]:
    """Price needed for a target margin on known cost."""
    cost = Decimal(i(values, "cost_cents"))
    target_bp = Decimal(i(values, "target_margin_bp"))
    if target_bp >= 10_000:
        raise unusable("out_of_range", "target margin must be below 100 percent")
    price = cost / (1 - target_bp / 10_000)
    return {"price_cents": ceil(price), "price_usd": v.format_money(ceil(price))}


def break_even(values: Values) -> dict[str, object]:
    """Pieces to cover fixed cost."""
    fixed = Decimal(i(values, "fixed_cost_cents"))
    contribution = Decimal(i(values, "price_cents") - i(values, "variable_cost_cents"))
    if contribution <= 0:
        raise unusable("no_contribution", "price must exceed variable cost per garment")
    qty = fixed / contribution
    return {"break_even_pieces": ceil(qty), "contribution_cents": int(contribution)}


def cost_per_minute(values: Values) -> dict[str, object]:
    """Factory cost of one standard minute from monthly overhead and output."""
    monthly = Decimal(i(values, "monthly_cost_cents"))
    minutes = positive(values, "earned_minutes_month")
    rate = monthly / minutes
    return {
        "cents_per_minute": v.quantize(rate, "0.0001"),
        "usd_per_minute": v.quantize(rate / 100, "0.0001"),
    }


def late_penalty(values: Values) -> dict[str, object]:
    """Buyer late-delivery penalty: basis points of order value per week."""
    order_value = Decimal(i(values, "order_value_cents"))
    weeks = d(values, "weeks_late")
    penalty = order_value * bp_frac(values, "penalty_bp_per_week") * weeks
    cap = order_value * bp_frac(values, "cap_bp")
    charged = min(penalty, cap) if cap else penalty
    return {
        "penalty_cents": ceil(charged),
        "penalty_usd": v.format_money(ceil(charged)),
        "capped": bool(cap and penalty > cap),
    }


def invoice_discount(values: Values) -> dict[str, object]:
    """Early-payment discount versus waiting for full terms."""
    amount = Decimal(i(values, "amount_cents"))
    discount = amount * bp_frac(values, "discount_bp")
    days_early = i(values, "days_early")
    annualised = (
        (discount / (amount - discount) * 365 / days_early * 100)
        if days_early and amount > discount
        else Decimal(0)
    )
    return {
        "discount_cents": ceil(discount),
        "pay_now_cents": int(amount - ceil(discount)),
        "annualised_rate_pct": v.quantize(annualised),
    }


def lc_charges(values: Values) -> dict[str, object]:
    """Letter-of-credit bank charges: percentage plus fixed fees."""
    amount = Decimal(i(values, "amount_cents"))
    pct_charge = amount * bp_frac(values, "charge_bp")
    total = pct_charge + Decimal(i(values, "fixed_fee_cents"))
    return {
        "percentage_charge_cents": ceil(pct_charge),
        "total_charges_cents": ceil(total),
        "net_received_cents": int(amount - ceil(total)),
    }


def currency_convert(values: Values) -> dict[str, object]:
    """Convert cents at an exact declared rate, refusing silent rounding loss."""
    amount = Decimal(i(values, "amount_cents"))
    rate = positive(values, "rate")
    converted = amount * rate
    return {
        "converted_cents": ceil(converted),
        "exact_cents": v.quantize(converted, "0.0001"),
        "rounding_cents": v.quantize(Decimal(ceil(converted)) - converted, "0.0001"),
    }


def cost_variance(values: Values) -> dict[str, object]:
    """Actual versus standard cost split into price and usage variance."""
    std_qty, act_qty = d(values, "standard_qty"), d(values, "actual_qty")
    std_price = Decimal(i(values, "standard_price_cents"))
    act_price = Decimal(i(values, "actual_price_cents"))
    price_var = (act_price - std_price) * act_qty
    usage_var = (act_qty - std_qty) * std_price
    return {
        "price_variance_cents": ceil(price_var),
        "usage_variance_cents": ceil(usage_var),
        "total_variance_cents": ceil(price_var + usage_var),
        "verdict": "adverse" if price_var + usage_var > 0 else "favourable",
    }


def working_capital(values: Values) -> dict[str, object]:
    """Cash tied up between paying for fabric and buyer payment."""
    fabric_days = i(values, "fabric_paid_days_before_shipment")
    terms = i(values, "buyer_terms_days")
    order_value = Decimal(i(values, "order_value_cents"))
    annual_bp = bp_frac(values, "annual_rate_bp")
    days = fabric_days + terms
    finance = order_value * annual_bp * Decimal(days) / 365
    return {
        "cash_cycle_days": days,
        "finance_cost_cents": ceil(finance),
        "finance_cost_pct": pct(finance, order_value) if order_value else Decimal(0),
    }


def milestone_split(values: Values) -> dict[str, object]:
    """Split an order value into deposit/production/shipment milestones."""
    total = i(values, "order_value_cents")
    deposit_bp, production_bp = i(values, "deposit_bp"), i(values, "production_bp")
    if deposit_bp + production_bp > 10_000:
        raise unusable("out_of_range", "milestone shares exceed 100 percent")
    deposit = total * deposit_bp // 10_000
    production = total * production_bp // 10_000
    return {
        "deposit_cents": deposit,
        "production_cents": production,
        "shipment_cents": total - deposit - production,
    }


def overhead_absorption(values: Values) -> dict[str, object]:
    """Overhead absorbed per garment at planned versus actual output."""
    overhead = Decimal(i(values, "monthly_overhead_cents"))
    planned = Decimal(i(values, "planned_pieces"))
    actual = Decimal(i(values, "actual_pieces"))
    if planned <= 0 or actual <= 0:
        raise unusable("out_of_range", "planned and actual pieces must be positive")
    return {
        "planned_cents_each": ceil(overhead / planned),
        "actual_cents_each": ceil(overhead / actual),
        "under_absorbed_cents": ceil(overhead - overhead / planned * actual),
    }


def quote_price(values: Values) -> dict[str, object]:
    """Quote price from cost with margin on price and agent commission."""
    cost = Decimal(i(values, "cost_cents"))
    margin_bp = Decimal(i(values, "margin_bp"))
    commission_bp = Decimal(i(values, "commission_bp"))
    if margin_bp + commission_bp >= 10000:
        raise unusable("out_of_range", "margin plus commission must stay below 100%")
    price = cost / (1 - (margin_bp + commission_bp) / 10000)
    price_cents = ceil(price)
    return {
        "cost_cents": int(cost),
        "price_cents": price_cents,
        "price_usd": v.format_money(price_cents),
        "margin_cents": ceil(price * margin_bp / 10000),
        "commission_cents": ceil(price * commission_bp / 10000),
    }


def payment_terms_cost(values: Values) -> dict[str, object]:
    """Financing cost of buyer payment terms at an annual rate."""
    amount = Decimal(i(values, "amount_cents"))
    days = i(values, "terms_days")
    rate_bp = Decimal(i(values, "annual_rate_bp"))
    cost = amount * rate_bp / 10000 * Decimal(days) / Decimal(365)
    return {
        "amount_cents": int(amount),
        "terms_days": days,
        "financing_cost_cents": ceil(cost),
        "effective_price_cents": int(amount) - ceil(cost),
        "cost_pct": pct(cost, amount) if amount else Decimal(0),
    }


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


FINANCE_CALCS: tuple[Calc, ...] = (
    C(
        "garment-cost",
        "consumption_m fabric_price_cents_per_m:int wastage_bp:bp=300 "
        "trims_cents:int smv_minutes labour_rate_cents_per_minute:int overhead_bp:bp=1000",
        garment_cost,
    ),
    C(
        "cmt-vs-fob",
        "quantity:int cmt_cents:int fob_price_cents:int fob_cost_cents:int",
        cmt_vs_fob,
    ),
    C("margin", "price_cents:int cost_cents:int", margin),
    C("target-price", "cost_cents:int target_margin_bp:bp", target_price),
    C("break-even", "fixed_cost_cents:int price_cents:int variable_cost_cents:int", break_even),
    C("cost-per-minute", "monthly_cost_cents:int earned_minutes_month", cost_per_minute),
    C(
        "late-penalty",
        "order_value_cents:int weeks_late penalty_bp_per_week:bp cap_bp:bp=0",
        late_penalty,
    ),
    C("invoice-discount", "amount_cents:int discount_bp:bp days_early:int", invoice_discount),
    C("lc-charges", "amount_cents:int charge_bp:bp fixed_fee_cents:int=0", lc_charges),
    C("currency-convert", "amount_cents:int rate", currency_convert),
    C(
        "cost-variance",
        "standard_qty actual_qty standard_price_cents:int actual_price_cents:int",
        cost_variance,
    ),
    C(
        "working-capital",
        "fabric_paid_days_before_shipment:int buyer_terms_days:int "
        "order_value_cents:int annual_rate_bp:bp",
        working_capital,
    ),
    C("milestone-split", "order_value_cents:int deposit_bp:bp production_bp:bp", milestone_split),
    C(
        "overhead-absorption",
        "monthly_overhead_cents:int planned_pieces:int actual_pieces:int",
        overhead_absorption,
    ),
    C("quote-price", "cost_cents:int margin_bp:bp commission_bp:bp=0", quote_price),
    C(
        "payment-terms-cost",
        "amount_cents:int terms_days:int annual_rate_bp:bp",
        payment_terms_cost,
    ),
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
    *TRADE_CALCS,
)
