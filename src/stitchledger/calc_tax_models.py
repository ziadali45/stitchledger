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


TAX_MODEL_CALCS: tuple[Calc, ...] = C.calcs
