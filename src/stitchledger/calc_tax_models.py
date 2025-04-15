"""Tax and asset arithmetic: VAT, duty, depreciation and provisions.

Garment margins are thin enough that tax timing is margin.
These calculators state VAT recovery lag, duty by origin share,
straight-line and reducing depreciation, provision cover and
withholding cost so finance prices the tax leg explicitly.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("finance")


@C("vat_cents:i recovery_days:i cost_of_capital_bp:bp")
def vat_recovery_lag_cost(values: Values) -> CalcResult:
    """Financing cost of VAT recovered after a stated lag.

    Input VAT paid now and recovered later is a loan to the
    state; lag days at cost of capital states its price, which
    belongs in export pricing beside fabric and labour.
    """
    vat_cents = values.positive_int("vat_cents")
    lag_days = values.positive_int("recovery_days")
    capital_share = values.bp_frac("cost_of_capital_bp")
    cost_cents = ceil(Decimal(vat_cents) * capital_share * lag_days / 365)
    return "lag_dear" if lag_days > 90 else "lag_standard", {
        "financing_cost_cents": cost_cents,
        "vat_cents": vat_cents,
        "recovery_days": lag_days,
    }


@C("import_value:m duty_bp:bp origin_share_bp:bp")
def duty_by_origin_share(values: Values) -> CalcResult:
    """Duty payable on the non-originating share of import value.

    Preference covers originating content only; duty on the
    remainder states what rules-of-origin failure costs on the
    same shipment, before the certificate is argued over.
    """
    import_cents = values.positive_int("import_value")
    duty_share = values.bp_frac("duty_bp")
    origin_share = values.bp_frac("origin_share_bp")
    dutiable = Decimal(import_cents) * (1 - origin_share)
    return "duty_heavy" if origin_share < Decimal("0.5") else "duty_light", {
        "duty_cents": ceil(dutiable * duty_share),
        "dutiable_cents": ceil(dutiable),
        "origin_share_pct": v.quantize(origin_share * 100),
    }


@C("asset_cost:m life_years:i residual:m")
def straight_line_depreciation(values: Values) -> CalcResult:
    """Straight-line depreciation per year and per month.

    Cost less residual over life is the annual charge; monthly
    figure states what each production month must carry for the
    machine, beside maintenance and energy.
    """
    cost_cents = values.positive_int("asset_cost")
    life_years = values.positive_int("life_years")
    residual_cents = values.integer("residual")
    if residual_cents < 0:
        raise out_of_range("residual cannot be negative", field="residual")
    if residual_cents > cost_cents:
        raise out_of_range("residual cannot exceed asset_cost", field="residual")
    annual_cents = ceil(Decimal(cost_cents - residual_cents) / life_years)
    return "life_short" if life_years < 5 else "life_standard", {
        "annual_charge_cents": annual_cents,
        "monthly_charge_cents": ceil(Decimal(annual_cents) / 12),
        "depreciable_cents": cost_cents - residual_cents,
    }


@C("book_value:m rate_bp:bp years:i")
def reducing_balance_depreciation(values: Values) -> CalcResult:
    """Reducing-balance book value after stated years at a rate.

    Book value compounded down at the stated rate states the
    carrying amount a lender or buyer sees; charge in year one
    beside it shows front-loading against straight line.
    """
    book_cents = values.positive_int("book_value")
    rate_share = values.bp_frac("rate_bp")
    year_count = values.positive_int("years")
    remaining = Decimal(book_cents) * (1 - rate_share) ** year_count
    return "rate_steep" if rate_share > Decimal("0.25") else "rate_standard", {
        "remaining_cents": ceil(remaining),
        "first_year_charge_cents": ceil(Decimal(book_cents) * rate_share),
        "total_charge_cents": book_cents - ceil(remaining),
    }


@C("receivables:m provision_bp:bp overdue:m")
def bad_debt_provision_cover(values: Values) -> CalcResult:
    """Bad-debt provision against receivables and overdue balance.

    Provision share of receivables stated beside overdue amount
    shows whether cover matches the risk actually sitting in
    the ledger or merely the policy percentage.
    """
    receivables_cents = values.positive_int("receivables")
    provision_share = values.bp_frac("provision_bp")
    overdue_cents = values.integer("overdue")
    if overdue_cents < 0:
        raise out_of_range("overdue cannot be negative", field="overdue")
    provision_cents = ceil(Decimal(receivables_cents) * provision_share)
    return "provision_thin" if provision_cents < overdue_cents else "provision_covered", {
        "provision_cents": provision_cents,
        "overdue_cents": overdue_cents,
        "cover_pct_of_overdue": v.quantize(
            Decimal(provision_cents) * 100 / overdue_cents if overdue_cents else Decimal(100)
        ),
    }


@C("royalty:m withholding_bp:bp")
def royalty_withholding_cost(values: Values) -> CalcResult:
    """Withholding tax cost on a royalty payment at a stated rate.

    Royalty grossed by withholding is the true licence cost;
    net to licensor beside tax withheld states what treaty
    relief would save on the same contract.
    """
    royalty_cents = values.positive_int("royalty")
    withholding_share = values.bp_frac("withholding_bp")
    tax_cents = ceil(Decimal(royalty_cents) * withholding_share)
    return "withholding_heavy" if withholding_share > Decimal("0.15") else "withholding_standard", {
        "tax_cents": tax_cents,
        "net_cents": royalty_cents - tax_cents,
        "gross_cents": royalty_cents,
    }


@C("profit:m tax_rate_bp:bp losses_carried:m")
def corporation_tax_estimate(values: Values) -> CalcResult:
    """Corporation tax estimate after losses carried forward.

    Profit sheltered by carried losses is taxable profit; tax
    at stated rate beside effective rate states what loss
    relief is worth this year, in exact cents.
    """
    profit_cents = values.positive_int("profit")
    tax_share = values.bp_frac("tax_rate_bp")
    losses_cents = values.integer("losses_carried")
    if losses_cents < 0:
        raise out_of_range("losses_carried cannot be negative", field="losses_carried")
    taxable_cents = max(profit_cents - losses_cents, 0)
    tax_cents = ceil(Decimal(taxable_cents) * tax_share)
    return "tax_sheltered" if taxable_cents == 0 else "tax_due", {
        "taxable_cents": taxable_cents,
        "tax_cents": tax_cents,
        "effective_rate_pct": v.quantize(Decimal(tax_cents) * 100 / profit_cents),
    }


@C("wages:m employer_rate_bp:bp")
def employer_payroll_burden(values: Values) -> CalcResult:
    """Employer payroll burden on a wage bill at a stated rate.

    Social contributions on wages are labour cost beyond the
    payslip; burden beside total cost states the multiplier
    costing must apply to every sewing minute.
    """
    wages_cents = values.positive_int("wages")
    burden_share = values.bp_frac("employer_rate_bp")
    burden_cents = ceil(Decimal(wages_cents) * burden_share)
    return "burden_heavy" if burden_share > Decimal("0.25") else "burden_standard", {
        "burden_cents": burden_cents,
        "total_cost_cents": wages_cents + burden_cents,
        "multiplier": v.quantize(Decimal(1) + burden_share, "0.0001"),
    }


@C("inventory:m write_down_bp:bp")
def inventory_write_down(values: Values) -> CalcResult:
    """Inventory write-down amount and carrying value after it.

    Obsolete fabric and trims written down by stated share
    states the profit charge and the honest stock value a
    lender should see against the warehouse.
    """
    inventory_cents = values.positive_int("inventory")
    write_share = values.bp_frac("write_down_bp")
    write_cents = ceil(Decimal(inventory_cents) * write_share)
    return "write_down_deep" if write_share > Decimal("0.2") else "write_down_standard", {
        "write_down_cents": write_cents,
        "carrying_cents": inventory_cents - write_cents,
        "write_down_pct": v.quantize(write_share * 100),
    }


@C("loan:m rate_bp:bp years:i")
def loan_interest_total(values: Values) -> CalcResult:
    """Simple loan interest total and monthly payment estimate.

    Principal at stated rate over years, simple interest,
    states total repayment and monthly burden beside it; the
    approximation is named, amortisation tables refine it.
    """
    loan_cents = values.positive_int("loan")
    rate_share = values.bp_frac("rate_bp")
    year_count = values.positive_int("years")
    interest_cents = ceil(Decimal(loan_cents) * rate_share * year_count)
    total_cents = loan_cents + interest_cents
    return "interest_heavy" if interest_cents > loan_cents // 2 else "interest_standard", {
        "interest_cents": interest_cents,
        "total_repayment_cents": total_cents,
        "monthly_cents": ceil(Decimal(total_cents) / (year_count * 12)),
    }


@C("capex:m grant_bp:bp")
def capital_grant_net_cost(values: Values) -> CalcResult:
    """Net capital cost after a percentage grant on equipment.

    Grant share of capex stated beside net cost is the cash
    the factory actually commits; depreciable base note keeps
    grant accounting from inflating the asset.
    """
    capex_cents = values.positive_int("capex")
    grant_share = values.bp_frac("grant_bp")
    grant_cents = ceil(Decimal(capex_cents) * grant_share)
    return "grant_generous" if grant_share > Decimal("0.3") else "grant_standard", {
        "grant_cents": grant_cents,
        "net_cost_cents": capex_cents - grant_cents,
        "grant_pct": v.quantize(grant_share * 100),
    }


@C("audit_fee:m findings:i")
def audit_cost_per_finding(values: Values) -> CalcResult:
    """Audit fee per finding and per production day equivalent.

    Compliance audit cost divided by findings states whether
    audits buy improvement or paperwork; fee beside findings
    keeps the conversation on closure, not ceremony.
    """
    fee_cents = values.positive_int("audit_fee")
    finding_count = values.positive_int("findings")
    per_finding = ceil(Decimal(fee_cents) / finding_count)
    return "audit_dear" if per_finding > 50000 else "audit_standard", {
        "cents_per_finding": per_finding,
        "fee_cents": fee_cents,
        "findings": finding_count,
    }


TAX_MODEL_CALCS: tuple[Calc, ...] = C.calcs
