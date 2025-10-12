"""Tax and asset arithmetic: VAT, duty, depreciation and provisions.

Garment margins are thin enough that tax timing is margin.
These calculators state VAT recovery lag, duty by origin share,
straight-line and reducing depreciation, provision cover and
withholding cost so finance prices the tax leg explicitly.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("finance")


@C("asset_cost:m life_years:i residual:m")
def straight_line_depreciation(values: Values) -> CalcResult:
    """Straight-line depreciation per year and per month.

    Cost less residual over life is the annual charge; monthly
    figure states what each production month must carry for the
    machine, beside maintenance and energy.
    """
    cost_cents = values.positive_int("asset_cost")
    life_years = values.positive_int("life_years")
    residual_cents = values.nonnegative_int("residual")
    if residual_cents > cost_cents:
        raise out_of_range("residual cannot exceed asset_cost", field="residual")
    annual_cents = ceil(Decimal(cost_cents - residual_cents) / life_years)
    return "life_short" if life_years < 5 else "life_standard", {
        "annual_charge_cents": annual_cents,
        "monthly_charge_cents": ceil(Decimal(annual_cents) / 12),
        "depreciable_cents": cost_cents - residual_cents,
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


C.models(
    "vat-recovery-lag-cost|vat_cents:i recovery_days:i cost_of_capital_bp:bp|"
    "vat_cents:positive_int:vat_cents,lag_days:positive_int:recovery_days,"
    "capital_share:bp_frac:cost_of_capital_bp|cost_cents=ceil(Decimal(vat_cents) * "
    "capital_share * lag_days / 365)|lag_dear lag_standard lag_days > 90|"
    "financing_cost_cents=cost_cents;vat_cents=vat_cents;recovery_days=lag_days|Financing cost "
    "of VAT recovered after a stated lag.~Input VAT paid now and recovered later is a loan to "
    "the state, lag days at cost of capital states its price, which belongs in export pricing "
    "beside fabric and labour.",
    "duty-by-origin-share|import_value:m duty_bp:bp origin_share_bp:bp|"
    "import_cents:positive_int:import_value,duty_share:bp_frac:duty_bp,"
    "origin_share:bp_frac:origin_share_bp|dutiable=Decimal(import_cents) * (1 - origin_share)|"
    "duty_heavy duty_light origin_share < Decimal('0.5')|duty_cents=ceil(dutiable * "
    "duty_share);dutiable_cents=ceil(dutiable);origin_share_pct=v.quantize(origin_share * 100)|"
    "Duty payable on the non-originating share of import value.~Preference covers originating "
    "content only, duty on the remainder states what rules-of-origin failure costs on the same "
    "shipment, before the certificate is argued over.",
    "reducing-balance-depreciation|book_value:m rate_bp:bp years:i|"
    "book_cents:positive_int:book_value,rate_share:bp_frac:rate_bp,"
    "year_count:positive_int:years|remaining=Decimal(book_cents) * (1 - rate_share) ** "
    "year_count|rate_steep rate_standard rate_share > Decimal('0.25')|"
    "remaining_cents=ceil(remaining);first_year_charge_cents=ceil(Decimal(book_cents) * "
    "rate_share);total_charge_cents=book_cents - ceil(remaining)|Reducing-balance book value "
    "after stated years at a rate.~Book value compounded down at the stated rate states the "
    "carrying amount a lender or buyer sees, charge in year one beside it shows front-loading "
    "against straight line.",
    "bad-debt-provision-cover|receivables:m provision_bp:bp overdue:m|"
    "receivables_cents:positive_int:receivables,provision_share:bp_frac:provision_bp,"
    "overdue_cents:nonnegative_int:overdue|provision_cents=ceil(Decimal(receivables_cents) * "
    "provision_share)|provision_thin provision_covered provision_cents < overdue_cents|"
    "provision_cents=provision_cents;overdue_cents=overdue_cents;"
    "cover_pct_of_overdue=v.quantize(Decimal(provision_cents) * 100 / overdue_cents if "
    "overdue_cents else Decimal(100))|Bad-debt provision against receivables and overdue "
    "balance.~Provision share of receivables stated beside overdue amount shows whether cover "
    "matches the risk actually sitting in the ledger or merely the policy percentage.",
    "royalty-withholding-cost|royalty:m withholding_bp:bp|royalty_cents:positive_int:royalty,"
    "withholding_share:bp_frac:withholding_bp|tax_cents=ceil(Decimal(royalty_cents) * "
    "withholding_share)|withholding_heavy withholding_standard withholding_share > "
    "Decimal('0.15')|tax_cents=tax_cents;net_cents=royalty_cents - tax_cents;"
    "gross_cents=royalty_cents|Withholding tax cost on a royalty payment at a stated "
    "rate.~Royalty grossed by withholding is the true licence cost, net to licensor beside tax "
    "withheld states what treaty relief would save on the same contract.",
    "corporation-tax-estimate|profit:m tax_rate_bp:bp losses_carried:m|"
    "profit_cents:positive_int:profit,tax_share:bp_frac:tax_rate_bp,"
    "losses_cents:nonnegative_int:losses_carried|taxable_cents=max(profit_cents - losses_cents,"
    " 0);tax_cents=ceil(Decimal(taxable_cents) * tax_share)|tax_sheltered tax_due "
    "taxable_cents == 0|taxable_cents=taxable_cents;tax_cents=tax_cents;"
    "effective_rate_pct=v.quantize(Decimal(tax_cents) * 100 / profit_cents)|Corporation tax "
    "estimate after losses carried forward.~Profit sheltered by carried losses is taxable "
    "profit, tax at stated rate beside effective rate states what loss relief is worth this "
    "year, in exact cents.",
    "employer-payroll-burden|wages:m employer_rate_bp:bp|wages_cents:positive_int:wages,"
    "burden_share:bp_frac:employer_rate_bp|burden_cents=ceil(Decimal(wages_cents) * "
    "burden_share)|burden_heavy burden_standard burden_share > Decimal('0.25')|"
    "burden_cents=burden_cents;total_cost_cents=wages_cents + burden_cents;"
    "multiplier=v.quantize(Decimal(1) + burden_share, '0.0001')|Employer payroll burden on a "
    "wage bill at a stated rate.~Social contributions on wages are labour cost beyond the "
    "payslip, burden beside total cost states the multiplier costing must apply to every "
    "sewing minute.",
    "inventory-write-down|inventory:m write_down_bp:bp|inventory_cents:positive_int:inventory,"
    "write_share:bp_frac:write_down_bp|write_cents=ceil(Decimal(inventory_cents) * "
    "write_share)|write_down_deep write_down_standard write_share > Decimal('0.2')|"
    "write_down_cents=write_cents;carrying_cents=inventory_cents - write_cents;"
    "write_down_pct=v.quantize(write_share * 100)|Inventory write-down amount and carrying "
    "value after it.~Obsolete fabric and trims written down by stated share states the profit "
    "charge and the honest stock value a lender should see against the warehouse.",
    "capital-grant-net-cost|capex:m grant_bp:bp|capex_cents:positive_int:capex,"
    "grant_share:bp_frac:grant_bp|grant_cents=ceil(Decimal(capex_cents) * grant_share)|"
    "grant_generous grant_standard grant_share > Decimal('0.3')|grant_cents=grant_cents;"
    "net_cost_cents=capex_cents - grant_cents;grant_pct=v.quantize(grant_share * 100)|Net "
    "capital cost after a percentage grant on equipment.~Grant share of capex stated beside "
    "net cost is the cash the factory actually commits, depreciable base note keeps grant "
    "accounting from inflating the asset.",
    "audit-cost-per-finding|audit_fee:m findings:i|fee_cents:positive_int:audit_fee,"
    "finding_count:positive_int:findings|per_finding=ceil(Decimal(fee_cents) / finding_count)|"
    "audit_dear audit_standard per_finding > 50000|cents_per_finding=per_finding;"
    "fee_cents=fee_cents;findings=finding_count|Audit fee per finding and per production day "
    "equivalent.~Compliance audit cost divided by findings states whether audits buy "
    "improvement or paperwork, fee beside findings keeps the conversation on closure, not "
    "ceremony.",
)

TAX_MODEL_CALCS: tuple[Calc, ...] = C.calcs
