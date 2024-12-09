"""Outsourcing arithmetic: make-or-buy, capacity, rejects, dual sourcing.

Vendor rates are paid on accepted pieces, so every comparison here
prices the accepted piece: transport and reject handling spread over
the pieces that survive. Capacity reservation and dual sourcing are
priced against the spot or single-source alternative they replace,
with the break-even stated rather than implied.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, bp_frac, ceil, grouped, i, pct, positive_int
from stitchledger.errors import unusable

C = grouped("finance")


@C(
    "fixed_setup_cents:i inhouse_variable_cents_per_piece:i"
    " vendor_rate_cents_per_piece:i transport_cents_per_piece:i=0"
    " reject_bp:bp=0 handling_cents_per_reject:i=0 planned_pieces:i"
)
def make_or_buy_volume(values: Values) -> dict[str, object]:
    """Break-even volume for in-house setup against the vendor rate.

    The vendor cost per accepted piece adds transport per sent piece
    and handling per rejected piece, spread over surviving pieces.
    In-house wins above the volume where its fixed setup amortises
    below that effective rate.
    """
    fixed = i(values, "fixed_setup_cents")
    variable = i(values, "inhouse_variable_cents_per_piece")
    make_or_rate = i(values, "vendor_rate_cents_per_piece")
    transport = i(values, "transport_cents_per_piece")
    reject_rate = bp_frac(values, "reject_bp")
    handling = i(values, "handling_cents_per_reject")
    planned = positive_int(values, "planned_pieces")
    if reject_rate >= 1:
        raise unusable("bad_reject_rate", "reject_bp must be below 10000")
    vendor_per_accepted = Decimal(make_or_rate) + (Decimal(transport) + reject_rate * handling) / (
        1 - reject_rate
    )
    make_or_margin = vendor_per_accepted - variable
    breakeven = ceil(Decimal(fixed) / make_or_margin) if make_or_margin > 0 else None
    inhouse_total = fixed + variable * planned
    vendor_total = v.quantize(vendor_per_accepted * planned, "1")
    if inhouse_total < vendor_total:
        make_or_verdict = "inhouse_cheaper"
    elif vendor_total < inhouse_total:
        make_or_verdict = "vendor_cheaper"
    else:
        make_or_verdict = "equal_cost"
    return {
        "vendor_cents_per_accepted": v.quantize(vendor_per_accepted),
        "inhouse_variable_cents_per_piece": variable,
        "margin_cents_per_piece": v.quantize(make_or_margin),
        "breakeven_pieces": breakeven,
        "planned_pieces": planned,
        "inhouse_total_cents": inhouse_total,
        "vendor_total_cents": vendor_total,
        "saving_cents": abs(Decimal(inhouse_total) - vendor_total),
        "verdict": make_or_verdict,
    }


@C(
    "reserved_pieces_per_day:i days:i reservation_fee_cents_per_piece:i"
    " utilisation_bp:bp spot_premium_cents_per_piece:i"
)
def capacity_reservation_cost(values: Values) -> dict[str, object]:
    """Reserved vendor capacity against paying the spot premium.

    The reservation fee is paid on every reserved piece whether used
    or not; the spot premium is paid only on pieces actually sent.
    Break-even utilisation is the fee over the premium.
    """
    per_day = positive_int(values, "reserved_pieces_per_day")
    capacity_reservation_days = positive_int(values, "days")
    fee = i(values, "reservation_fee_cents_per_piece")
    utilisation = bp_frac(values, "utilisation_bp")
    premium = positive_int(values, "spot_premium_cents_per_piece")
    reserved = per_day * capacity_reservation_days
    used = Decimal(reserved) * utilisation
    reservation_cost = reserved * fee
    spot_cost = used * premium
    saving = spot_cost - reservation_cost
    if saving > 0:
        capacity_reservation_verdict = "reservation_pays"
    elif saving < 0:
        capacity_reservation_verdict = "spot_cheaper"
    else:
        capacity_reservation_verdict = "break_even"
    return {
        "reserved_pieces": reserved,
        "used_pieces": v.quantize(used, "1"),
        "idle_pieces": v.quantize(Decimal(reserved) - used, "1"),
        "reservation_cost_cents": reservation_cost,
        "spot_premium_cost_cents": v.quantize(spot_cost, "1"),
        "saving_cents": v.quantize(saving, "1"),
        "effective_fee_cents_per_used_piece": (
            v.quantize(Decimal(reservation_cost) / used) if used else None
        ),
        "breakeven_utilisation_pct": v.quantize(Decimal(fee) * 100 / premium),
        "verdict": capacity_reservation_verdict,
    }


@C(
    "pieces:i base_rate_cents_per_piece:i premium_bp:bp days_saved:i"
    " late_penalty_cents_per_day:i avoided_chargeback_cents:i=0"
)
def expedite_premium(values: Values) -> dict[str, object]:
    """Expedite premium against the late penalty and chargebacks avoided."""
    expedite_premium_pieces = positive_int(values, "pieces")
    expedite_premium_rate = i(values, "base_rate_cents_per_piece")
    premium_rate = bp_frac(values, "premium_bp")
    days_saved = positive_int(values, "days_saved")
    penalty_per_day = i(values, "late_penalty_cents_per_day")
    chargeback = i(values, "avoided_chargeback_cents")
    base_cost = expedite_premium_pieces * expedite_premium_rate
    premium = Decimal(base_cost) * premium_rate
    benefit = Decimal(days_saved * penalty_per_day + chargeback)
    net = benefit - premium
    if net > 0:
        expedite_premium_verdict = "expedite"
    elif net < 0:
        expedite_premium_verdict = "not_worth_it"
    else:
        expedite_premium_verdict = "break_even"
    return {
        "base_cost_cents": base_cost,
        "premium_cents": v.quantize(premium, "1"),
        "penalty_avoided_cents": days_saved * penalty_per_day,
        "benefit_cents": v.quantize(benefit, "1"),
        "net_benefit_cents": v.quantize(net, "1"),
        "premium_cents_per_day_saved": v.quantize(premium / days_saved, "1"),
        "verdict": expedite_premium_verdict,
    }


@C(
    "rejected_pieces:i garment_value_cents_per_piece:i"
    " vendor_rate_cents_per_piece:i chargeback_bp:bp cap_cents:i=0"
)
def reject_chargeback(values: Values) -> dict[str, object]:
    """Chargeback recoverable from a vendor for rejected pieces.

    The chargeback is a stated share of garment value per rejected
    piece, optionally capped. The vendor rate on rejected pieces is
    never paid, and is stated separately from the value loss so the
    two are not double-counted.
    """
    rejected = i(values, "rejected_pieces")
    reject_chargeback_value = i(values, "garment_value_cents_per_piece")
    reject_chargeback_rate = i(values, "vendor_rate_cents_per_piece")
    chargeback_rate = bp_frac(values, "chargeback_bp")
    cap = i(values, "cap_cents")
    gross_loss = rejected * reject_chargeback_value
    uncapped = Decimal(rejected * reject_chargeback_value) * chargeback_rate
    recoverable = min(uncapped, Decimal(cap)) if cap else uncapped
    capped = bool(cap) and uncapped > cap
    if chargeback_rate == 0 or rejected == 0:
        reject_chargeback_verdict = "no_chargeback"
    elif capped:
        reject_chargeback_verdict = "capped"
    else:
        reject_chargeback_verdict = "recoverable"
    return {
        "gross_value_loss_cents": gross_loss,
        "chargeback_cents_per_piece": v.quantize(
            Decimal(reject_chargeback_value) * chargeback_rate
        ),
        "uncapped_chargeback_cents": v.quantize(uncapped, "1"),
        "recoverable_cents": v.quantize(recoverable, "1"),
        "cap_applied": capped,
        "net_value_loss_cents": v.quantize(Decimal(gross_loss) - recoverable, "1"),
        "unpaid_vendor_rate_cents": rejected * reject_chargeback_rate,
        "verdict": reject_chargeback_verdict,
    }


@C("payable_cents:i retention_bp:bp retention_days:i annual_rate_bp:bp")
def retention_financing_cost(values: Values) -> dict[str, object]:
    """Financing cost of holding a retention from a vendor payable.

    Retention protects against late defects but the vendor prices the
    wait: the held amount at the stated annual rate over the holding
    days is the cost, stated against the whole payable.
    """
    payable = positive_int(values, "payable_cents")
    retention_rate = bp_frac(values, "retention_bp")
    retention_financing_days = i(values, "retention_days")
    annual_rate = bp_frac(values, "annual_rate_bp")
    retained = Decimal(payable) * retention_rate
    financing = retained * annual_rate * retention_financing_days / 365
    effective_pct = pct(financing, Decimal(payable))
    if retention_rate == 0:
        retention_financing_verdict = "no_retention"
    elif effective_pct > 1:
        retention_financing_verdict = "retention_costly"
    else:
        retention_financing_verdict = "retention_cheap"
    return {
        "retained_cents": v.quantize(retained, "1"),
        "released_now_cents": v.quantize(Decimal(payable) - retained, "1"),
        "financing_cost_cents": v.quantize(financing, "1"),
        "effective_cost_pct_of_payable": effective_pct,
        "verdict": retention_financing_verdict,
    }


@C(
    "total_pieces:i primary_capacity:i secondary_capacity:i"
    " primary_rate_cents:i secondary_rate_cents:i min_secondary_bp:bp=0"
)
def dual_sourcing_split(values: Values) -> dict[str, object]:
    """Split volume between a cheaper primary and a qualified secondary.

    The secondary takes the larger of its minimum qualifying share
    and whatever the primary cannot hold. The premium over the
    all-primary rate is the price of keeping the second source warm.
    """
    dual_sourcing_total = positive_int(values, "total_pieces")
    primary_capacity = i(values, "primary_capacity")
    secondary_capacity = i(values, "secondary_capacity")
    primary_rate = i(values, "primary_rate_cents")
    secondary_rate = i(values, "secondary_rate_cents")
    min_share = bp_frac(values, "min_secondary_bp")
    if secondary_rate < primary_rate:
        raise unusable("bad_rates", "secondary_rate_cents must not undercut the primary rate")
    minimum_secondary = ceil(Decimal(dual_sourcing_total) * min_share)
    if minimum_secondary > secondary_capacity:
        raise unusable(
            "min_share_unavailable", "secondary capacity cannot hold the minimum qualifying share"
        )
    secondary = max(minimum_secondary, dual_sourcing_total - primary_capacity)
    if secondary > secondary_capacity or secondary > dual_sourcing_total:
        raise unusable("insufficient_capacity", "combined capacity cannot hold total_pieces")
    primary = dual_sourcing_total - secondary
    total_cost = primary * primary_rate + secondary * secondary_rate
    premium = total_cost - dual_sourcing_total * primary_rate
    return {
        "primary_pieces": primary,
        "secondary_pieces": secondary,
        "secondary_share_pct": pct(Decimal(secondary), Decimal(dual_sourcing_total)),
        "primary_cost_cents": primary * primary_rate,
        "secondary_cost_cents": secondary * secondary_rate,
        "total_cost_cents": total_cost,
        "blended_cents_per_piece": v.quantize(Decimal(total_cost) / dual_sourcing_total),
        "qualification_premium_cents": premium,
        "verdict": "dual_sourced" if secondary else "single_sourced",
    }


OUTSOURCING_CALCS: tuple[Calc, ...] = C.calcs
