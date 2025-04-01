"""Working-capital arithmetic: receivables, payables and stock days.

Garment factories fund fabric months before buyers pay. These
calculators state days sales outstanding, payables days, stock
turnover, early-payment discount value, overdraft cost and credit
insurance premium so cash tied in the cycle is a managed figure.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("finance")


@C("receivables:m annual_sales:m terms_days:i")
def receivables_days_sales(values: Values) -> CalcResult:
    """Days sales outstanding against stated buyer payment terms.

    Receivables over annual sales times 365 is how long cash
    waits after shipment; against terms it states whether
    buyers pay late or terms themselves are the funding gap.
    """
    receivables_cents = values.positive_int("receivables")
    sales_cents = values.positive_int("annual_sales")
    terms_days = values.positive_int("terms_days")
    days_outstanding = Decimal(receivables_cents) * 365 / sales_cents
    return "collections_slow" if days_outstanding > terms_days else "collections_held", {
        "days_outstanding": v.quantize(days_outstanding),
        "terms_days": terms_days,
        "excess_days": v.quantize(days_outstanding - terms_days),
    }


@C("payables:m annual_purchases:m terms_days:i")
def payables_days_cost(values: Values) -> CalcResult:
    """Days payables outstanding against supplier payment terms.

    Payables over annual purchases times 365 is supplier funding
    the factory actually takes; beyond terms it is borrowed
    goodwill that fabric suppliers price back in.
    """
    payables_cents = values.positive_int("payables")
    purchases_cents = values.positive_int("annual_purchases")
    terms_days = values.positive_int("terms_days")
    days_outstanding = Decimal(payables_cents) * 365 / purchases_cents
    return "payables_stretched" if days_outstanding > terms_days else "payables_held", {
        "days_outstanding": v.quantize(days_outstanding),
        "terms_days": terms_days,
        "supplier_funding_cents": payables_cents,
    }


@C("inventory_value:m annual_cost:m")
def inventory_turnover_value(values: Values) -> CalcResult:
    """Inventory turnover and days of stock at annual cost rate.

    Annual cost over stock value is turns per year; days of
    stock is the cash sitting in fabric and trims stated as
    time, which is how the warehouse feels it.
    """
    inventory_cents = values.positive_int("inventory_value")
    cost_cents = values.positive_int("annual_cost")
    turns = Decimal(cost_cents) / inventory_cents
    days_of_stock = Decimal(365) / turns
    return "stock_heavy" if days_of_stock > 90 else "stock_lean", {
        "turns_per_year": v.quantize(turns),
        "days_of_stock": v.quantize(days_of_stock),
        "inventory_cents": inventory_cents,
    }


@C("invoice:m discount_bp:bp days_early:i annual_rate_bp:bp")
def early_payment_discount(values: Values) -> CalcResult:
    """Early-payment discount value against borrowing cost saved.

    Discount for paying early is worth taking when its
    annualised rate beats the borrowing rate; both figures
    together stop treasury habit deciding by default.
    """
    invoice_cents = values.positive_int("invoice")
    discount_share = values.bp_frac("discount_bp")
    days_early = values.positive_int("days_early")
    annual_rate = values.bp_frac("annual_rate_bp")
    discount_cents = ceil(Decimal(invoice_cents) * discount_share)
    borrowing_saved = ceil(Decimal(invoice_cents) * annual_rate * days_early / 365)
    return "discount_worth_taking" if discount_cents > borrowing_saved else "discount_thin", {
        "discount_cents": discount_cents,
        "borrowing_saved_cents": borrowing_saved,
        "net_gain_cents": discount_cents - borrowing_saved,
    }


@C("limit:m drawn:m rate_bp:bp days:i")
def overdraft_utilisation_cost(values: Values) -> CalcResult:
    """Overdraft utilisation share and interest for stated days.

    Drawn against limit is headroom; interest for the days
    drawn is the price of the funding gap, stated before the
    bank statement explains it.
    """
    limit_cents = values.positive_int("limit")
    drawn_cents = values.positive_int("drawn")
    rate_share = values.bp_frac("rate_bp")
    day_count = values.positive_int("days")
    if drawn_cents > limit_cents:
        raise out_of_range("drawn cannot exceed limit", field="drawn")
    interest_cents = ceil(Decimal(drawn_cents) * rate_share * day_count / 365)
    utilisation = Decimal(drawn_cents) / limit_cents
    return "headroom_thin" if utilisation > Decimal("0.85") else "headroom_held", {
        "utilisation_pct": v.quantize(utilisation * 100),
        "interest_cents": interest_cents,
        "headroom_cents": limit_cents - drawn_cents,
    }


@C("insured_sales:m premium_bp:bp cover_bp:bp")
def credit_insurance_premium(values: Values) -> CalcResult:
    """Credit insurance premium and covered share of insured sales.

    Premium rate on insured sales with the cover share states
    what buyer-default protection costs and what it actually
    pays when a buyer fails mid-season.
    """
    sales_cents = values.positive_int("insured_sales")
    premium_share = values.bp_frac("premium_bp")
    cover_share = values.bp_frac("cover_bp")
    premium_cents = ceil(Decimal(sales_cents) * premium_share)
    return "cover_partial" if cover_share < Decimal("0.9") else "cover_full", {
        "premium_cents": premium_cents,
        "covered_cents": ceil(Decimal(sales_cents) * cover_share),
        "uncovered_cents": sales_cents - ceil(Decimal(sales_cents) * cover_share),
    }


WORKING_CAPITAL_MODEL_CALCS: tuple[Calc, ...] = C.calcs
