"""Sourcing arithmetic: supplier scorecards and allocation choices.

Where a garment is made decides its cost, lead time and risk.
These calculators state supplier score weighting, allocation
shares, switching cost and concentration so sourcing decisions
carry arithmetic beside relationship.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("planning")


@C("quality_bp:bp delivery_bp:bp cost_bp:bp")
def supplier_scorecard_weighted(values: Values) -> CalcResult:
    """Weighted supplier score from quality, delivery and cost.

    Quality and delivery weighted above cost states the buying
    policy in one number; component shares beside it stop a
    cheap late supplier hiding inside an average.
    """
    quality_share = values.bp_frac("quality_bp")
    delivery_share = values.bp_frac("delivery_bp")
    cost_share = values.bp_frac("cost_bp")
    score = (
        quality_share * Decimal("0.4")
        + delivery_share * Decimal("0.4")
        + cost_share * Decimal("0.2")
    )
    return "supplier_strong" if score >= Decimal("0.8") else "supplier_weak", {
        "weighted_score_pct": v.quantize(score * 100),
        "quality_pct": v.quantize(quality_share * 100),
        "delivery_pct": v.quantize(delivery_share * 100),
        "cost_pct": v.quantize(cost_share * 100),
    }


@C("supplier_units:i total_units:i")
def supplier_concentration_share(values: Values) -> CalcResult:
    """Single-supplier concentration share of total units.

    Supplier over total units states dependency; above half,
    one factory's problem becomes the buyer's season problem,
    which the verdict names before allocation repeats it.
    """
    supplier_units = values.positive_int("supplier_units")
    total_units = values.positive_int("total_units")
    if supplier_units > total_units:
        raise out_of_range("supplier_units cannot exceed total_units", field="supplier_units")
    share = Decimal(supplier_units) / total_units
    return "concentration_high" if share > Decimal("0.5") else "concentration_held", {
        "concentration_pct": v.quantize(share * 100),
        "other_supplier_units": total_units - supplier_units,
        "total_units": total_units,
    }


@C("switching_cost:m saving_per_unit:m units:i")
def supplier_switching_payback(values: Values) -> CalcResult:
    """Supplier switching payback units from cost and unit saving.

    Switching cost over saving per unit states volume needed
    to repay the move; against order size it separates
    sourcing strategy from churn.
    """
    switching_cents = values.positive_int("switching_cost")
    saving_cents = values.positive_int("saving_per_unit")
    unit_count = values.positive_int("units")
    payback_units = ceil(Decimal(switching_cents) / saving_cents)
    return "switch_pays" if unit_count >= payback_units else "switch_thin", {
        "payback_units": payback_units,
        "net_saving_cents": unit_count * saving_cents - switching_cents,
        "units": unit_count,
    }


@C("lead_days:i buffer_days:i")
def sourcing_lead_time_cover(values: Values) -> CalcResult:
    """Lead-time cover share from buffer against supplier lead time.

    Buffer over lead days states schedule protection; thin
    cover beside long lead names the expediting bill before
    the season writes it.
    """
    lead_days = values.positive_int("lead_days")
    buffer_days = values.integer("buffer_days")
    if buffer_days < 0:
        raise out_of_range("buffer_days cannot be negative", field="buffer_days")
    share = Decimal(buffer_days) / lead_days
    return "cover_thin" if share < Decimal("0.1") else "cover_held", {
        "cover_pct": v.quantize(share * 100),
        "total_days": lead_days + buffer_days,
        "lead_days": lead_days,
    }


@C("defect_rate_bp:bp units:i rework_cost:m")
def supplier_quality_cost(values: Values) -> CalcResult:
    """Supplier quality cost from defect rate and rework price.

    Units times defect rate times rework cost states hidden
    price of a cheap supplier; defects beside cost keep the
    conversation on pieces, not percentages alone.
    """
    defect_share = values.bp_frac("defect_rate_bp")
    unit_count = values.positive_int("units")
    rework_cents = values.positive_int("rework_cost")
    defects = ceil(Decimal(unit_count) * defect_share)
    return "quality_dear" if defect_share > Decimal("0.03") else "quality_held", {
        "expected_defects": defects,
        "quality_cost_cents": defects * rework_cents,
        "defect_rate_pct": v.quantize(defect_share * 100),
    }


@C("on_time:i deliveries:i")
def supplier_delivery_reliability(values: Values) -> CalcResult:
    """Supplier on-time delivery share from delivery counts.

    On-time over total deliveries states reliability plainly;
    late count beside share is the expediting workload the
    buyer actually staffed for.
    """
    on_time_count = values.integer("on_time")
    delivery_count = values.positive_int("deliveries")
    if on_time_count < 0 or on_time_count > delivery_count:
        raise out_of_range("on_time must be between zero and deliveries", field="on_time")
    share = Decimal(on_time_count) / delivery_count
    return "delivery_unreliable" if share < Decimal("0.9") else "delivery_held", {
        "on_time_pct": v.quantize(share * 100),
        "late_deliveries": delivery_count - on_time_count,
        "deliveries": delivery_count,
    }


SOURCING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
