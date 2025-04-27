"""Insurance arithmetic: cover, deductibles and claim exposure.

Factories insure stock, shipments and liability, then discover
gaps at claim time. These calculators state cover adequacy,
deductible trade-offs, premium allocation and expected loss so
insurance buying carries arithmetic beside the broker quote.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped

C = grouped("finance")


@C("insured_value:m stock_value:m")
def stock_cover_adequacy(values: Values) -> CalcResult:
    """Stock insurance cover share against actual stock value.

    Insured over stock value states under-insurance; shortfall
    beside it is the average-clause exposure a fire would
    reveal, priced before renewal.
    """
    insured_cents = values.positive_int("insured_value")
    stock_cents = values.positive_int("stock_value")
    share = Decimal(insured_cents) / stock_cents
    return "under_insured" if share < Decimal("0.9") else "cover_adequate", {
        "cover_pct": v.quantize(share * 100),
        "shortfall_cents": max(stock_cents - insured_cents, 0),
        "stock_value_cents": stock_cents,
    }


@C("premium:m deductible:m expected_claims:i average_claim:m")
def deductible_tradeoff(values: Values) -> CalcResult:
    """Total insurance cost with deductible over expected claims.

    Premium plus expected deductible payments states true
    annual cost; against average claim it shows whether a
    higher deductible saves money or merely shifts it.
    """
    premium_cents = values.positive_int("premium")
    deductible_cents = values.positive_int("deductible")
    claim_count = values.positive_int("expected_claims")
    average_cents = values.positive_int("average_claim")
    retained_cents = min(deductible_cents, average_cents) * claim_count
    return "deductible_heavy" if retained_cents > premium_cents else "deductible_held", {
        "total_cost_cents": premium_cents + retained_cents,
        "retained_cents": retained_cents,
        "premium_cents": premium_cents,
    }


@C("premium:m shipments:i shipment_value:m")
def marine_premium_per_shipment(values: Values) -> CalcResult:
    """Marine premium per shipment and as share of shipment value.

    Annual premium over shipments states unit cover cost; share
    of shipment value beside it is the rate buyers argue over
    in CIF pricing, in exact cents.
    """
    premium_cents = values.positive_int("premium")
    shipment_count = values.positive_int("shipments")
    value_cents = values.positive_int("shipment_value")
    per_shipment = ceil(Decimal(premium_cents) / shipment_count)
    return "premium_dear" if per_shipment * 100 > value_cents else "premium_standard", {
        "cents_per_shipment": per_shipment,
        "premium_share_pct": v.quantize(Decimal(per_shipment) * 100 / value_cents),
        "shipments": shipment_count,
    }


@C("loss_probability_bp:bp loss_value:m")
def expected_loss_estimate(values: Values) -> CalcResult:
    """Expected annual loss from probability and loss value.

    Probability times loss value is the actuarial centre of
    risk; premium beside this figure in negotiation separates
    insurer margin from genuine exposure.
    """
    probability_share = values.bp_frac("loss_probability_bp")
    loss_cents = values.positive_int("loss_value")
    expected_cents = ceil(Decimal(loss_cents) * probability_share)
    return "risk_material" if expected_cents > 100000 else "risk_standard", {
        "expected_loss_cents": expected_cents,
        "probability_pct": v.quantize(probability_share * 100),
        "loss_value_cents": loss_cents,
    }


@C("payroll:m rate_per_hundred_bp:bp")
def liability_premium_estimate(values: Values) -> CalcResult:
    """Employers liability premium from payroll at a stated rate.

    Payroll times rate states premium; per-worker figure would
    need headcount, so payroll share is named plainly instead
    of inventing a denominator.
    """
    payroll_cents = values.positive_int("payroll")
    rate_share = values.bp_frac("rate_per_hundred_bp")
    premium_cents = ceil(Decimal(payroll_cents) * rate_share)
    return "premium_heavy" if rate_share > Decimal("0.02") else "premium_standard", {
        "premium_cents": premium_cents,
        "rate_pct_of_payroll": v.quantize(rate_share * 100),
        "payroll_cents": payroll_cents,
    }


@C("claim_value:m recovery_bp:bp legal_cost:m")
def claim_recovery_net(values: Values) -> CalcResult:
    """Net claim recovery after recovery share and legal cost.

    Claim times recovery share less legal cost states whether
    pursuing the claim pays; gross beside net keeps settlement
    offers comparable on one figure.
    """
    claim_cents = values.positive_int("claim_value")
    recovery_share = values.bp_frac("recovery_bp")
    legal_cents = values.positive_int("legal_cost")
    recovered_cents = ceil(Decimal(claim_cents) * recovery_share)
    return "recovery_thin" if recovered_cents <= legal_cents else "recovery_held", {
        "recovered_cents": recovered_cents,
        "net_cents": recovered_cents - legal_cents,
        "legal_cost_cents": legal_cents,
    }


INSURANCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
