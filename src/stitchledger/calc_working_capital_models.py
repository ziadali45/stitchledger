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


@C("principal:m rate_bp:bp months:i")
def term_loan_payment(values: Values) -> CalcResult:
    """Level monthly payment on a term loan at a stated rate.

    Annuity payment from principal, monthly rate and term is
    the debt-service figure cash planning must carry; total
    interest states the price of the machine money.
    """
    principal_cents = values.positive_int("principal")
    annual_rate = values.bp_frac("rate_bp")
    month_count = values.positive_int("months")
    monthly_rate = annual_rate / 12
    if monthly_rate == 0:
        payment_cents = ceil(Decimal(principal_cents) / month_count)
    else:
        factor = (1 + monthly_rate) ** month_count
        payment_cents = ceil(Decimal(principal_cents) * monthly_rate * factor / (factor - 1))
    total_cents = payment_cents * month_count
    return "debt_dear" if annual_rate > Decimal("0.15") else "debt_standard", {
        "monthly_payment_cents": payment_cents,
        "total_paid_cents": total_cents,
        "total_interest_cents": total_cents - principal_cents,
    }


@C("receivables:m overdue:m provision_bp:bp")
def bad_debt_provision(values: Values) -> CalcResult:
    """Bad-debt provision on overdue receivables at a stated rate.

    Provision rate on the overdue slice, not the whole ledger,
    is the expected loss; against total receivables it states
    how much of the book is already doubtful.
    """
    receivables_cents = values.positive_int("receivables")
    overdue_cents = values.positive_int("overdue")
    provision_share = values.bp_frac("provision_bp")
    if overdue_cents > receivables_cents:
        raise out_of_range("overdue cannot exceed receivables", field="overdue")
    provision_cents = ceil(Decimal(overdue_cents) * provision_share)
    return "provision_heavy" if provision_cents > receivables_cents // 20 else "provision_light", {
        "provision_cents": provision_cents,
        "overdue_share_pct": v.quantize(Decimal(overdue_cents) * 100 / receivables_cents),
        "net_receivables_cents": receivables_cents - provision_cents,
    }


C.models(
    "receivables-days-sales|receivables:m annual_sales:m terms_days:i|"
    "receivables_cents:positive_int:receivables,sales_cents:positive_int:annual_sales,"
    "terms_days:positive_int:terms_days|days_outstanding=Decimal(receivables_cents) * 365 / "
    "sales_cents|collections_slow collections_held days_outstanding > terms_days|"
    "days_outstanding=v.quantize(days_outstanding);terms_days=terms_days;"
    "excess_days=v.quantize(days_outstanding - terms_days)|Days sales outstanding against "
    "stated buyer payment terms.~Receivables over annual sales times 365 is how long cash "
    "waits after shipment, against terms it states whether buyers pay late or terms themselves "
    "are the funding gap.",
    "payables-days-cost|payables:m annual_purchases:m terms_days:i|"
    "payables_cents:positive_int:payables,purchases_cents:positive_int:annual_purchases,"
    "terms_days:positive_int:terms_days|days_outstanding=Decimal(payables_cents) * 365 / "
    "purchases_cents|payables_stretched payables_held days_outstanding > terms_days|"
    "days_outstanding=v.quantize(days_outstanding);terms_days=terms_days;"
    "supplier_funding_cents=payables_cents|Days payables outstanding against supplier payment "
    "terms.~Payables over annual purchases times 365 is supplier funding the factory actually "
    "takes, beyond terms it is borrowed goodwill that fabric suppliers price back in.",
    "inventory-turnover-value|inventory_value:m annual_cost:m|"
    "inventory_cents:positive_int:inventory_value,cost_cents:positive_int:annual_cost|"
    "turns=Decimal(cost_cents) / inventory_cents;days_of_stock=Decimal(365) / turns|"
    "stock_heavy stock_lean days_of_stock > 90|turns_per_year=v.quantize(turns);"
    "days_of_stock=v.quantize(days_of_stock);inventory_cents=inventory_cents|Inventory "
    "turnover and days of stock at annual cost rate.~Annual cost over stock value is turns per "
    "year, days of stock is the cash sitting in fabric and trims stated as time, which is how "
    "the warehouse feels it.",
    "early-payment-discount|invoice:m discount_bp:bp days_early:i annual_rate_bp:bp|"
    "invoice_cents:positive_int:invoice,discount_share:bp_frac:discount_bp,"
    "days_early:positive_int:days_early,annual_rate:bp_frac:annual_rate_bp|"
    "discount_cents=ceil(Decimal(invoice_cents) * discount_share);"
    "borrowing_saved=ceil(Decimal(invoice_cents) * annual_rate * days_early / 365)|"
    "discount_worth_taking discount_thin discount_cents > borrowing_saved|"
    "discount_cents=discount_cents;borrowing_saved_cents=borrowing_saved;"
    "net_gain_cents=discount_cents - borrowing_saved|Early-payment discount value against "
    "borrowing cost saved.~Discount for paying early is worth taking when its annualised rate "
    "beats the borrowing rate, both figures together stop treasury habit deciding by default.",
    "credit-insurance-premium|insured_sales:m premium_bp:bp cover_bp:bp|"
    "sales_cents:positive_int:insured_sales,premium_share:bp_frac:premium_bp,"
    "cover_share:bp_frac:cover_bp|premium_cents=ceil(Decimal(sales_cents) * premium_share)|"
    "cover_partial cover_full cover_share < Decimal('0.9')|premium_cents=premium_cents;"
    "covered_cents=ceil(Decimal(sales_cents) * cover_share);uncovered_cents=sales_cents - "
    "ceil(Decimal(sales_cents) * cover_share)|Credit insurance premium and covered share of "
    "insured sales.~Premium rate on insured sales with the cover share states what "
    "buyer-default protection costs and what it actually pays when a buyer fails mid-season.",
    "growth-funding-need|sales:m gross_margin_bp:bp working_capital_bp:bp|"
    "sales_cents:positive_int:sales,margin_share:bp_frac:gross_margin_bp,"
    "capital_share:bp_frac:working_capital_bp|margin_cents=ceil(Decimal(sales_cents) * "
    "margin_share);capital_cents=ceil(Decimal(sales_cents) * capital_share)|growth_hungry "
    "growth_funded capital_cents > margin_cents|gross_margin_cents=margin_cents;"
    "working_capital_cents=capital_cents;funding_gap_cents=capital_cents - margin_cents|"
    "Working capital absorbed by sales growth at stated intensity.~Growth consumes cash in "
    "receivables and stock before margin arrives, capital absorbed against gross margin states "
    "whether growth funds itself or needs the overdraft.",
    "cash-runway-months|cash:m monthly_burn:m|cash_cents:positive_int:cash,"
    "burn_cents:positive_int:monthly_burn|runway=Decimal(cash_cents) / burn_cents|runway_short "
    "runway_held runway < 3|runway_months=v.quantize(runway);runway_weeks=v.quantize(runway * "
    "Decimal('4.33'));cash_cents=cash_cents|Cash runway in months at the stated monthly "
    "burn.~Cash over burn is how long the factory operates without new money, under three "
    "months every decision becomes a treasury decision, which the verdict names plainly.",
    "stock-obsolescence-charge|stock_value:m obsolescence_bp:bp months:i|"
    "stock_cents:positive_int:stock_value,charge_share:bp_frac:obsolescence_bp,"
    "month_count:positive_int:months|annual_charge=ceil(Decimal(stock_cents) * charge_share);"
    "period_charge=ceil(Decimal(annual_charge) * month_count / 12)|write_down_heavy "
    "write_down_standard charge_share > Decimal('0.1')|annual_charge_cents=annual_charge;"
    "period_charge_cents=period_charge;net_stock_cents=stock_cents - period_charge|"
    "Obsolescence charge on stock held over stated months.~Slow fabric and trims lose value "
    "with age, charge rate over the holding period states the write-down the accounts must "
    "take before the stock is counted at hope value.",
    "receivables-funding-cost|sales:m collection_days:i cost_of_capital_bp:bp|"
    "sales_cents:positive_int:sales,collection_days:positive_int:collection_days,"
    "capital_rate:bp_frac:cost_of_capital_bp|carried_cents=ceil(Decimal(sales_cents) * "
    "collection_days / 365);funding_cents=ceil(Decimal(carried_cents) * capital_rate)|"
    "terms_dear terms_standard collection_days > 90|carried_cents=carried_cents;"
    "funding_cost_cents=funding_cents;funding_pct_of_sales=v.quantize(Decimal(funding_cents) * "
    "100 / sales_cents, '0.0001')|Funding cost of carrying receivables for collection "
    "days.~Sales carried for collection days at the cost of capital is the price of buyer "
    "terms, per garment order it belongs in the price negotiation, not in year-end interest "
    "surprise.",
)

WORKING_CAPITAL_MODEL_CALCS: tuple[Calc, ...] = C.calcs
