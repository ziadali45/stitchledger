"""Costing arithmetic in exact cents and Decimal quantities."""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Param, Values, d, i, pct
from stitchledger.errors import unusable

P = Param


def _cents(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def garment_cost(values: Values) -> dict[str, object]:
    """Full FOB cost per garment from fabric, trims, labour and overhead."""
    fabric = d(values, "consumption_m") * Decimal(i(values, "fabric_price_cents_per_m"))
    fabric *= 1 + Decimal(i(values, "wastage_bp")) / 10_000
    trims = Decimal(i(values, "trims_cents"))
    labour = d(values, "smv_minutes") * Decimal(i(values, "labour_rate_cents_per_minute"))
    subtotal = fabric + trims + labour
    overhead = subtotal * Decimal(i(values, "overhead_bp")) / 10_000
    total = subtotal + overhead
    return {
        "fabric_cents": _cents(fabric),
        "trims_cents": int(trims),
        "labour_cents": _cents(labour),
        "overhead_cents": _cents(overhead),
        "total_cost_cents": _cents(total),
        "total_cost_usd": v.format_money(_cents(total)),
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
    price = Decimal(i(values, "price_cents"))
    cost = Decimal(i(values, "cost_cents"))
    if price <= 0:
        raise unusable("out_of_range", "price_cents must be positive", field="price_cents")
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
    return {"price_cents": _cents(price), "price_usd": v.format_money(_cents(price))}


def break_even(values: Values) -> dict[str, object]:
    fixed = Decimal(i(values, "fixed_cost_cents"))
    contribution = Decimal(i(values, "price_cents") - i(values, "variable_cost_cents"))
    if contribution <= 0:
        raise unusable("no_contribution", "price must exceed variable cost per garment")
    qty = fixed / contribution
    return {
        "break_even_pieces": int(qty.to_integral_value(rounding=ROUND_CEILING)),
        "contribution_cents": int(contribution),
    }


def cost_per_minute(values: Values) -> dict[str, object]:
    """Factory cost of one standard minute from monthly overhead and output."""
    monthly = Decimal(i(values, "monthly_cost_cents"))
    minutes = d(values, "earned_minutes_month")
    if minutes <= 0:
        raise unusable("out_of_range", "earned_minutes_month must be positive")
    rate = monthly / minutes
    return {
        "cents_per_minute": v.quantize(rate, "0.0001"),
        "usd_per_minute": v.quantize(rate / 100, "0.0001"),
    }


def late_penalty(values: Values) -> dict[str, object]:
    """Buyer late-delivery penalty: basis points of order value per week."""
    order_value = Decimal(i(values, "order_value_cents"))
    weeks = d(values, "weeks_late")
    penalty = order_value * Decimal(i(values, "penalty_bp_per_week")) / 10_000 * weeks
    cap = order_value * Decimal(i(values, "cap_bp")) / 10_000
    charged = min(penalty, cap) if cap else penalty
    return {
        "penalty_cents": _cents(charged),
        "penalty_usd": v.format_money(_cents(charged)),
        "capped": bool(cap and penalty > cap),
    }


def invoice_discount(values: Values) -> dict[str, object]:
    """Early-payment discount versus waiting for full terms."""
    amount = Decimal(i(values, "amount_cents"))
    discount = amount * Decimal(i(values, "discount_bp")) / 10_000
    days_early = i(values, "days_early")
    annualised = (
        (discount / (amount - discount) * 365 / days_early * 100)
        if days_early and amount > discount
        else Decimal(0)
    )
    return {
        "discount_cents": _cents(discount),
        "pay_now_cents": int(amount - _cents(discount)),
        "annualised_rate_pct": v.quantize(annualised),
    }


def lc_charges(values: Values) -> dict[str, object]:
    """Letter-of-credit bank charges: percentage plus fixed fees."""
    amount = Decimal(i(values, "amount_cents"))
    pct_charge = amount * Decimal(i(values, "charge_bp")) / 10_000
    total = pct_charge + Decimal(i(values, "fixed_fee_cents"))
    return {
        "percentage_charge_cents": _cents(pct_charge),
        "total_charges_cents": _cents(total),
        "net_received_cents": int(amount - _cents(total)),
    }


def currency_convert(values: Values) -> dict[str, object]:
    """Convert cents at an exact declared rate, refusing silent rounding loss."""
    amount = Decimal(i(values, "amount_cents"))
    rate = d(values, "rate")
    if rate <= 0:
        raise unusable("out_of_range", "rate must be positive", field="rate")
    converted = amount * rate
    return {
        "converted_cents": _cents(converted),
        "exact_cents": v.quantize(converted, "0.0001"),
        "rounding_cents": v.quantize(Decimal(_cents(converted)) - converted, "0.0001"),
    }


def cost_variance(values: Values) -> dict[str, object]:
    """Actual versus standard cost split into price and usage variance."""
    std_qty, act_qty = d(values, "standard_qty"), d(values, "actual_qty")
    std_price = Decimal(i(values, "standard_price_cents"))
    act_price = Decimal(i(values, "actual_price_cents"))
    price_var = (act_price - std_price) * act_qty
    usage_var = (act_qty - std_qty) * std_price
    return {
        "price_variance_cents": _cents(price_var),
        "usage_variance_cents": _cents(usage_var),
        "total_variance_cents": _cents(price_var + usage_var),
        "verdict": "adverse" if price_var + usage_var > 0 else "favourable",
    }


def working_capital(values: Values) -> dict[str, object]:
    """Cash tied up between paying for fabric and buyer payment."""
    fabric_days = i(values, "fabric_paid_days_before_shipment")
    terms = i(values, "buyer_terms_days")
    order_value = Decimal(i(values, "order_value_cents"))
    annual_bp = Decimal(i(values, "annual_rate_bp")) / 10_000
    days = fabric_days + terms
    finance = order_value * annual_bp * Decimal(days) / 365
    return {
        "cash_cycle_days": days,
        "finance_cost_cents": _cents(finance),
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
        "planned_cents_each": _cents(overhead / planned),
        "actual_cents_each": _cents(overhead / actual),
        "under_absorbed_cents": _cents(overhead - overhead / planned * actual),
    }


FINANCE_CALCS: tuple[Calc, ...] = (
    Calc(
        "garment-cost",
        "finance",
        (
            P("consumption_m"),
            P("fabric_price_cents_per_m", "int"),
            P("wastage_bp", "bp", default="300"),
            P("trims_cents", "int"),
            P("smv_minutes"),
            P("labour_rate_cents_per_minute", "int"),
            P("overhead_bp", "bp", default="1000"),
        ),
        garment_cost,
        "full FOB cost per garment",
    ),
    Calc(
        "cmt-vs-fob",
        "finance",
        (
            P("quantity", "int"),
            P("cmt_cents", "int"),
            P("fob_price_cents", "int"),
            P("fob_cost_cents", "int"),
        ),
        cmt_vs_fob,
        "CMT charge versus FOB margin",
    ),
    Calc(
        "margin",
        "finance",
        (P("price_cents", "int"), P("cost_cents", "int")),
        margin,
        "margin and markup percent",
    ),
    Calc(
        "target-price",
        "finance",
        (P("cost_cents", "int"), P("target_margin_bp", "bp")),
        target_price,
        "price for a target margin",
    ),
    Calc(
        "break-even",
        "finance",
        (P("fixed_cost_cents", "int"), P("price_cents", "int"), P("variable_cost_cents", "int")),
        break_even,
        "pieces to cover fixed cost",
    ),
    Calc(
        "cost-per-minute",
        "finance",
        (P("monthly_cost_cents", "int"), P("earned_minutes_month")),
        cost_per_minute,
        "factory cost per standard minute",
    ),
    Calc(
        "late-penalty",
        "finance",
        (
            P("order_value_cents", "int"),
            P("weeks_late"),
            P("penalty_bp_per_week", "bp"),
            P("cap_bp", "bp", default="0"),
        ),
        late_penalty,
        "late delivery penalty with cap",
    ),
    Calc(
        "invoice-discount",
        "finance",
        (P("amount_cents", "int"), P("discount_bp", "bp"), P("days_early", "int")),
        invoice_discount,
        "early payment discount annualised",
    ),
    Calc(
        "lc-charges",
        "finance",
        (P("amount_cents", "int"), P("charge_bp", "bp"), P("fixed_fee_cents", "int", default="0")),
        lc_charges,
        "letter of credit charges",
    ),
    Calc(
        "currency-convert",
        "finance",
        (P("amount_cents", "int"), P("rate")),
        currency_convert,
        "exact currency conversion",
    ),
    Calc(
        "cost-variance",
        "finance",
        (
            P("standard_qty"),
            P("actual_qty"),
            P("standard_price_cents", "int"),
            P("actual_price_cents", "int"),
        ),
        cost_variance,
        "price and usage variance",
    ),
    Calc(
        "working-capital",
        "finance",
        (
            P("fabric_paid_days_before_shipment", "int"),
            P("buyer_terms_days", "int"),
            P("order_value_cents", "int"),
            P("annual_rate_bp", "bp"),
        ),
        working_capital,
        "cash cycle finance cost",
    ),
    Calc(
        "milestone-split",
        "finance",
        (P("order_value_cents", "int"), P("deposit_bp", "bp"), P("production_bp", "bp")),
        milestone_split,
        "payment milestone split",
    ),
    Calc(
        "overhead-absorption",
        "finance",
        (P("monthly_overhead_cents", "int"), P("planned_pieces", "int"), P("actual_pieces", "int")),
        overhead_absorption,
        "overhead per garment planned versus actual",
    ),
)
