"""Order ladders: penalty, terms, repeat-order and deposit depth.

The ladder half of the order-depth family, split so each module
reads as one table; registry order is preserved in the finance
binder.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.calc_order_depth import order_median
from stitchledger.engine import CalcResult, Values, calcs_from, ceil, paired_lengths, pct
from stitchledger.engine import finance as C
from stitchledger.errors import out_of_range


@C("order_values_cents:t weeks_late:t penalty_bp_per_week:bp cap_bp:bp=0")
def penalty_exposure_ladder(values: Values) -> CalcResult:
    """Late-penalty exposure per order with the contract cap applied.

    The cap binds order by order, so exposure summed from a mean
    lateness overstates what buyers can actually deduct; capped
    orders are counted because past the cap further delay is free
    to the factory and expensive only in goodwill.
    """
    order_values = values.int_list("order_values_cents")
    weeks_late = values.int_list("weeks_late")
    orders = paired_lengths(order_values, weeks_late, "order_values_cents/weeks_late")
    rate_bp = values.integer("penalty_bp_per_week")
    cap_bp = values.integer("cap_bp")
    penalties: list[int] = []
    capped = 0
    for value, weeks in zip(order_values, weeks_late, strict=True):
        accrued_bp = weeks * rate_bp
        if cap_bp and accrued_bp > cap_bp:
            capped += 1
            accrued_bp = cap_bp
        penalties.append(ceil(Decimal(value * accrued_bp) / 10_000))
    total_value = sum(order_values)
    total_penalty = sum(penalties)
    penalty_share = pct(Decimal(total_penalty), Decimal(total_value))
    if capped:
        verdict = "penalty_exposure_capped"
    elif penalty_share >= 2:
        verdict = "penalty_exposure_material"
    else:
        verdict = "penalty_exposure_light"
    return verdict, {
        "orders": orders,
        "total_order_value_cents": total_value,
        "total_penalty_cents": total_penalty,
        "penalty_share_pct": penalty_share,
        "capped_orders": capped,
        "largest_penalty_cents": max(penalties),
        "mean_weeks_late": v.quantize(Decimal(sum(weeks_late)) / orders),
    }


@C("terms_days:t values_cents:t long_terms_days:i=60")
def buyer_terms_spread(values: Values) -> CalcResult:
    """Buyer payment terms weighted by the value riding on them.

    A simple mean of terms days treats a small buyer on ninety days
    like the main buyer on thirty; weighting by order value states
    the terms the cash book actually waits under, and the long-terms
    value share names the tail financing the factory.
    """
    terms = values.int_list("terms_days")
    buyer_values = values.int_list("values_cents")
    buyers = paired_lengths(terms, buyer_values, "terms_days/values_cents")
    long_days = values.positive_int("long_terms_days")
    if any(value <= 0 for value in buyer_values):
        raise out_of_range("values_cents entries must be positive", field="values_cents")
    total_value = sum(buyer_values)
    weighted = Decimal(sum(day * value for day, value in zip(terms, buyer_values, strict=True)))
    weighted_terms = weighted / total_value
    long_value = sum(
        value for day, value in zip(terms, buyer_values, strict=True) if day > long_days
    )
    long_share = pct(Decimal(long_value), Decimal(total_value))
    if long_share >= 20:
        verdict = "buyer_terms_long_heavy"
    elif weighted_terms > 45:
        verdict = "buyer_terms_extended"
    else:
        verdict = "buyer_terms_standard"
    return verdict, {
        "buyers": buyers,
        "total_value_cents": total_value,
        "weighted_terms_days": v.quantize(weighted_terms),
        "shortest_terms_days": min(terms),
        "longest_terms_days": max(terms),
        "long_terms_value_cents": long_value,
        "long_terms_value_share_pct": long_share,
    }


@C("buyer_order_counts:t repeat_min_orders:i=3")
def repeat_order_share(values: Values) -> CalcResult:
    """Orders per buyer split into repeat and single-order buyers.

    A book of many buyers ordering once is a sales treadmill; the
    share of orders coming from buyers past the repeat threshold
    states how much of the programme renews itself, and the
    single-order count prices the churn behind the headline.
    """
    counts = values.int_list("buyer_order_counts")
    repeat_min = values.positive_int("repeat_min_orders")
    if any(count <= 0 for count in counts):
        raise out_of_range(
            "buyer_order_counts entries must be positive", field="buyer_order_counts"
        )
    total_orders = sum(counts)
    repeat_counts = [count for count in counts if count >= repeat_min]
    repeat_share = pct(Decimal(sum(repeat_counts)), Decimal(total_orders))
    if repeat_share >= 50:
        verdict = "repeat_order_led"
    elif repeat_counts:
        verdict = "repeat_order_mixed"
    else:
        verdict = "repeat_order_thin"
    return verdict, {
        "buyers": len(counts),
        "total_orders": total_orders,
        "repeat_buyers": len(repeat_counts),
        "repeat_orders": sum(repeat_counts),
        "repeat_order_share_pct": repeat_share,
        "single_order_buyers": sum(1 for count in counts if count == 1),
        "mean_orders_per_buyer": v.quantize(Decimal(total_orders) / len(counts)),
    }


@C("lead_days:t promised_days:i")
def order_lead_time_spread(values: Values) -> CalcResult:
    """Actual order lead days against the promised lead time.

    The mean can sit inside the promise while half the orders run
    past it; the over-promise share and the longest lead state the
    service buyers experience, and mean slack states the buffer
    the average order still carries.
    """
    lead = values.int_list("lead_days")
    promised = values.positive_int("promised_days")
    if any(days <= 0 for days in lead):
        raise out_of_range("lead_days entries must be positive", field="lead_days")
    mean_lead = Decimal(sum(lead)) / len(lead)
    over = sum(1 for days in lead if days > promised)
    over_share = pct(Decimal(over), Decimal(len(lead)))
    if over_share >= 25:
        verdict = "lead_time_overrun"
    elif over:
        verdict = "lead_time_tight"
    else:
        verdict = "lead_time_within"
    return verdict, {
        "orders": len(lead),
        "mean_lead_days": v.quantize(mean_lead),
        "median_lead_days": v.quantize(order_median(lead)),
        "longest_lead_days": max(lead),
        "orders_over_promise": over,
        "over_promise_share_pct": over_share,
        "mean_slack_days": v.quantize(Decimal(promised) - mean_lead),
    }


@C("cancelled_quantities:t unit_price_cents:i sunk_bp:bp")
def cancellation_loss_profile(values: Values) -> CalcResult:
    """Cancelled order quantities priced into revenue and sunk cost.

    Lost revenue overstates the damage where fabric can be reused
    and understates it where trims are buyer-specific; the sunk
    share separates the two, and the largest cancellation share
    states whether one buyer decision caused the hole.
    """
    cancelled = values.int_list("cancelled_quantities")
    unit_price = values.positive_int("unit_price_cents")
    sunk_bp = values.integer("sunk_bp")
    if any(quantity <= 0 for quantity in cancelled):
        raise out_of_range(
            "cancelled_quantities entries must be positive", field="cancelled_quantities"
        )
    total_quantity = sum(cancelled)
    lost_revenue = total_quantity * unit_price
    largest_share = pct(Decimal(max(cancelled)), Decimal(total_quantity))
    if largest_share >= 50:
        verdict = "cancellation_concentrated"
    elif len(cancelled) >= 4:
        verdict = "cancellation_spread"
    else:
        verdict = "cancellation_contained"
    return verdict, {
        "cancelled_orders": len(cancelled),
        "cancelled_quantity": total_quantity,
        "lost_revenue_cents": lost_revenue,
        "sunk_cost_cents": ceil(Decimal(lost_revenue * sunk_bp) / 10_000),
        "largest_cancellation_quantity": max(cancelled),
        "largest_cancellation_share_pct": largest_share,
        "mean_cancelled_quantity": v.quantize(Decimal(total_quantity) / len(cancelled)),
    }


@C("order_values_cents:t deposits_cents:t min_cover_bp:bp=3000")
def deposit_cover_ladder(values: Values) -> CalcResult:
    """Deposits held per order against a minimum cover share.

    Cover judged on totals lets one well-deposited order hide the
    order with nothing down; the shortfall is summed order by
    order against the minimum, so the cash still to collect before
    fabric is cut is stated exactly.
    """
    order_values = values.int_list("order_values_cents")
    deposits = values.int_list("deposits_cents")
    orders = paired_lengths(order_values, deposits, "order_values_cents/deposits_cents")
    min_cover_bp = values.integer("min_cover_bp")
    shortfall = 0
    undercovered = 0
    for value, deposit in zip(order_values, deposits, strict=True):
        required = ceil(Decimal(value * min_cover_bp) / 10_000)
        if deposit < required:
            undercovered += 1
            shortfall += required - deposit
    total_value = sum(order_values)
    total_deposits = sum(deposits)
    cover_share = pct(Decimal(total_deposits), Decimal(total_value))
    if undercovered:
        verdict = "deposit_cover_short"
    elif cover_share >= 50:
        verdict = "deposit_cover_strong"
    else:
        verdict = "deposit_cover_met"
    return verdict, {
        "orders": orders,
        "total_order_value_cents": total_value,
        "total_deposits_cents": total_deposits,
        "deposit_cover_pct": cover_share,
        "undercovered_orders": undercovered,
        "deposit_shortfall_cents": shortfall,
        "orders_without_deposit": sum(1 for deposit in deposits if deposit == 0),
    }


ORDER_LADDER_CALCS = calcs_from(__name__)
