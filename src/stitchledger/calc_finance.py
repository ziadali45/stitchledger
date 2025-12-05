"""Costing arithmetic in exact cents and Decimal quantities."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_buyer_econ import BUYER_ECON_CALCS
from stitchledger.calc_cash import CASH_CALCS
from stitchledger.calc_channel_models import CHANNEL_MODEL_CALCS
from stitchledger.calc_commercial_models import COMMERCIAL_MODEL_CALCS
from stitchledger.calc_finance_models import FINANCE_MODEL_CALCS
from stitchledger.calc_insurance_models import INSURANCE_MODEL_CALCS
from stitchledger.calc_outsourcing import OUTSOURCING_CALCS
from stitchledger.calc_range_models import RANGE_MODEL_CALCS
from stitchledger.calc_tax_models import TAX_MODEL_CALCS
from stitchledger.calc_trade import TRADE_CALCS
from stitchledger.calc_trade_finance_models import TRADE_FINANCE_MODEL_CALCS
from stitchledger.calc_trade_risk import TRADE_RISK_CALCS
from stitchledger.calc_working_capital_models import WORKING_CAPITAL_MODEL_CALCS
from stitchledger.engine import CalcResult, Values, calcs_from, ceil, model_rows, pct
from stitchledger.engine import finance as C
from stitchledger.errors import fail, out_of_range


@C(
    "consumption_m fabric_price_cents_per_m:i wastage_bp:bp=300 trims_cents:i smv_minutes "
    "labour_rate_cents_per_minute:i overhead_bp:bp=1000"
)
def garment_cost(values: Values) -> dict[str, object]:
    """Full FOB cost per garment from fabric, trims, labour and overhead."""
    fabric = values.decimal("consumption_m") * Decimal(values.integer("fabric_price_cents_per_m"))
    fabric *= 1 + values.bp_frac("wastage_bp")
    trims = Decimal(values.integer("trims_cents"))
    labour = values.decimal("smv_minutes") * Decimal(values.integer("labour_rate_cents_per_minute"))
    subtotal = fabric + trims + labour
    overhead = subtotal * values.bp_frac("overhead_bp")
    garment_cost_total = subtotal + overhead
    return {
        "fabric_cents": ceil(fabric),
        "trims_cents": int(trims),
        "labour_cents": ceil(labour),
        "overhead_cents": ceil(overhead),
        "total_cost_cents": ceil(garment_cost_total),
        "total_cost_usd": v.format_money(ceil(garment_cost_total)),
        "fabric_share_pct": pct(fabric, garment_cost_total) if garment_cost_total else Decimal(0),
    }


@C("quantity:i cmt_cents:i fob_price_cents:i fob_cost_cents:i")
def cmt_vs_fob(values: Values) -> dict[str, object]:
    """Compare CMT charge against full-package margin on the same order."""
    qty = Decimal(values.integer("quantity"))
    cmt = Decimal(values.integer("cmt_cents")) * qty
    fob_revenue = Decimal(values.integer("fob_price_cents")) * qty
    fob_cost = Decimal(values.integer("fob_cost_cents")) * qty
    return {
        "cmt_revenue_cents": int(cmt),
        "fob_revenue_cents": int(fob_revenue),
        "fob_margin_cents": int(fob_revenue - fob_cost),
        "fob_margin_pct": pct(fob_revenue - fob_cost, fob_revenue) if fob_revenue else Decimal(0),
        "better": "fob" if fob_revenue - fob_cost > cmt else "cmt",
    }


@C("fixed_cost_cents:i price_cents:i variable_cost_cents:i")
def break_even(values: Values) -> dict[str, object]:
    """Pieces to cover fixed cost."""
    fixed = Decimal(values.integer("fixed_cost_cents"))
    contribution = Decimal(values.integer("price_cents") - values.integer("variable_cost_cents"))
    if contribution <= 0:
        fail("no_contribution", "price must exceed variable cost per garment")
    qty = fixed / contribution
    return {"break_even_pieces": ceil(qty), "contribution_cents": int(contribution)}


@C("order_value_cents:i weeks_late penalty_bp_per_week:bp cap_bp:bp=0")
def late_penalty(values: Values) -> dict[str, object]:
    """Buyer late-delivery penalty: basis points of order value per week."""
    order_value = Decimal(values.integer("order_value_cents"))
    weeks = values.decimal("weeks_late")
    penalty = order_value * values.bp_frac("penalty_bp_per_week") * weeks
    cap = order_value * values.bp_frac("cap_bp")
    charged = min(penalty, cap) if cap else penalty
    return {
        "penalty_cents": ceil(charged),
        "penalty_usd": v.format_money(ceil(charged)),
        "capped": bool(cap and penalty > cap),
    }


_FINANCE_MODELS_1 = model_rows("finance",
    "invoice-discount|amount_cents:i discount_bp:bp days_early:i|days_early:integer:days_early,"
    "amount_cents:integer:amount_cents,discount_bp:bp_frac:discount_bp|"
    "invoice_discount_amount=Decimal(amount_cents);discount=invoice_discount_amount * "
    "discount_bp;annualised=discount / (invoice_discount_amount - discount) * 365 / days_early "
    "* 100 if days_early and invoice_discount_amount > discount else Decimal(0)|-|"
    "discount_cents=ceil(discount);pay_now_cents=int(invoice_discount_amount - ceil(discount));"
    "annualised_rate_pct=v.quantize(annualised)|Early-payment discount versus waiting for full "
    "terms.",
)


@C("amount_cents:i charge_bp:bp fixed_fee_cents:i=0")
def lc_charges(values: Values) -> dict[str, object]:
    """Letter-of-credit bank charges: percentage plus fixed fees."""
    lc_charges_amount = Decimal(values.integer("amount_cents"))
    pct_charge = lc_charges_amount * values.bp_frac("charge_bp")
    lc_charges_total = pct_charge + Decimal(values.integer("fixed_fee_cents"))
    return {
        "percentage_charge_cents": ceil(pct_charge),
        "total_charges_cents": ceil(lc_charges_total),
        "net_received_cents": int(lc_charges_amount - ceil(lc_charges_total)),
    }


@C("standard_qty actual_qty standard_price_cents:i actual_price_cents:i")
def cost_variance(values: Values) -> CalcResult:
    """Actual versus standard cost split into price and usage variance."""
    std_qty, act_qty = values.decimal("standard_qty"), values.decimal("actual_qty")
    std_price = Decimal(values.integer("standard_price_cents"))
    act_price = Decimal(values.integer("actual_price_cents"))
    price_var = (act_price - std_price) * act_qty
    usage_var = (act_qty - std_qty) * std_price
    return "adverse" if price_var + usage_var > 0 else "favourable", {
        "price_variance_cents": ceil(price_var),
        "usage_variance_cents": ceil(usage_var),
        "total_variance_cents": ceil(price_var + usage_var),
    }


@C("order_value_cents:i deposit_bp:bp production_bp:bp")
def milestone_split(values: Values) -> dict[str, object]:
    """Split an order value into deposit/production/shipment milestones."""
    milestone_split_total = values.integer("order_value_cents")
    deposit_bp, production_bp = values.integer("deposit_bp"), values.integer("production_bp")
    if deposit_bp + production_bp > 10_000:
        raise out_of_range("milestone shares exceed 100 percent")
    deposit = milestone_split_total * deposit_bp // 10_000
    production = milestone_split_total * production_bp // 10_000
    return {
        "deposit_cents": deposit,
        "production_cents": production,
        "shipment_cents": milestone_split_total - deposit - production,
    }


_FINANCE_MODELS_2 = model_rows("finance",
    "margin|price_cents:i cost_cents:i|price:positive_int+dec:price_cents,"
    "cost:integer+dec:cost_cents|-|-|margin_cents=int(price - cost);margin_pct=pct(price - "
    "cost, price);markup_pct=pct(price - cost, cost) if cost else Decimal(0)|Margin and markup "
    "percent..",
    "target-price|cost_cents:i target_margin_bp:bp|cost:integer+dec:cost_cents,"
    "target_bp:integer+dec:target_margin_bp|!2:out_of_range:target margin must be below 100 "
    "percent::target_bp >= 10000;price=cost / (1 - target_bp / 10000)|-|"
    "price_cents=ceil(price);price_usd=v.format_money(ceil(price))|Price needed for a target "
    "margin on known cost..",
    "cost-per-minute|monthly_cost_cents:i earned_minutes_month|"
    "monthly:integer+dec:monthly_cost_cents,minutes:positive:earned_minutes_month|"
    "cost_per_rate=monthly / minutes|-|cents_per_minute=v.quantize(cost_per_rate, '0.0001');"
    "usd_per_minute=v.quantize(cost_per_rate / 100, '0.0001')|Factory cost of one standard "
    "minute from monthly overhead and output..",
    "currency-convert|amount_cents:i rate|currency_convert_amount:integer+dec:amount_cents,"
    "currency_convert_rate:positive:rate|converted=currency_convert_amount * "
    "currency_convert_rate|-|converted_cents=ceil(converted);exact_cents=v.quantize(converted, "
    "'0.0001');rounding_cents=v.quantize(Decimal(ceil(converted)) - converted, '0.0001')|"
    "Convert cents at an exact declared rate, refusing silent rounding loss..",
    "working-capital|fabric_paid_days_before_shipment:i buyer_terms_days:i order_value_cents:i "
    "annual_rate_bp:bp|fabric_days:integer:fabric_paid_days_before_shipment,"
    "terms:integer:buyer_terms_days,order_value:integer+dec:order_value_cents,"
    "annual_bp:bp_frac:annual_rate_bp|working_capital_days=fabric_days + terms;"
    "finance=order_value * annual_bp * Decimal(working_capital_days) / 365|-|"
    "cash_cycle_days=working_capital_days;finance_cost_cents=ceil(finance);"
    "finance_cost_pct=pct(finance, order_value) if order_value else Decimal(0)|Cash tied up "
    "between paying for fabric and buyer payment..",
    "overhead-absorption|monthly_overhead_cents:i planned_pieces:i actual_pieces:i|"
    "overhead:integer+dec:monthly_overhead_cents,planned:integer+dec:planned_pieces,"
    "actual:integer+dec:actual_pieces|!2:out_of_range:planned and actual pieces must be "
    "positive::planned <= 0 or actual <= 0|-|planned_cents_each=ceil(overhead / planned);"
    "actual_cents_each=ceil(overhead / actual);under_absorbed_cents=ceil(overhead - overhead / "
    "planned * actual)|Overhead absorbed per garment at planned versus actual output..",
    "quote-price|cost_cents:i margin_bp:bp commission_bp:bp=0|cost:integer+dec:cost_cents,"
    "margin_bp:integer+dec:margin_bp,commission_bp:integer+dec:commission_bp|"
    "!2:out_of_range:margin plus commission must stay below 100%::margin_bp + commission_bp >= "
    "10000;price=cost / (1 - (margin_bp + commission_bp) / 10000);price_cents=ceil(price)|-|"
    "cost_cents=int(cost);price_cents;price_usd=v.format_money(price_cents);"
    "margin_cents=ceil(price * margin_bp / 10000);commission_cents=ceil(price * commission_bp "
    "/ 10000)|Quote price from cost with margin on price and agent commission..",
    "payment-terms-cost|amount_cents:i terms_days:i annual_rate_bp:bp|"
    "payment_terms_amount:integer+dec:amount_cents,payment_terms_days:integer:terms_days,"
    "rate_bp:integer+dec:annual_rate_bp|cost=payment_terms_amount * rate_bp / 10000 * "
    "Decimal(payment_terms_days) / Decimal(365)|-|amount_cents=int(payment_terms_amount);"
    "terms_days=payment_terms_days;financing_cost_cents=ceil(cost);"
    "effective_price_cents=int(payment_terms_amount) - ceil(cost);cost_pct=pct(cost, "
    "payment_terms_amount) if payment_terms_amount else Decimal(0)|Financing cost of buyer "
    "payment terms at an annual rate..",
)

FINANCE_CALCS = (
    calcs_from(__name__) + _FINANCE_MODELS_1 + _FINANCE_MODELS_2
    + CASH_CALCS
    + COMMERCIAL_MODEL_CALCS
    + TRADE_CALCS
    + BUYER_ECON_CALCS
    + OUTSOURCING_CALCS
    + TRADE_RISK_CALCS
    + FINANCE_MODEL_CALCS
    + RANGE_MODEL_CALCS
    + CHANNEL_MODEL_CALCS
    + TRADE_FINANCE_MODEL_CALCS
    + WORKING_CAPITAL_MODEL_CALCS
    + TAX_MODEL_CALCS
    + INSURANCE_MODEL_CALCS
)
