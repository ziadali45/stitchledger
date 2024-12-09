"""Quality analytics arithmetic: control limits, escapes, staffing, COPQ.

EWMA and X-bar/R limits use the declared constants, defect escape
prices what sampling cannot see in the unsampled remainder of an
accepted lot, and rework and inspection capacity are stated in
operator-days rather than hopes. Quality cost splits prevention and
appraisal from internal and external failure.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import (
    Calc,
    Values,
    bp_frac,
    ceil,
    d,
    grouped,
    i,
    pct,
    poisson_acceptance,
    positive,
    positive_int,
)
from stitchledger.errors import unusable

C = grouped("quality")

# X-bar/R constants by subgroup size: (A2, D3, D4).
XBAR_R_CONSTANTS: dict[int, tuple[Decimal, Decimal, Decimal]] = {
    2: (Decimal("1.880"), Decimal("0"), Decimal("3.267")),
    3: (Decimal("1.023"), Decimal("0"), Decimal("2.574")),
    4: (Decimal("0.729"), Decimal("0"), Decimal("2.282")),
    5: (Decimal("0.577"), Decimal("0"), Decimal("2.114")),
    6: (Decimal("0.483"), Decimal("0"), Decimal("2.004")),
    7: (Decimal("0.419"), Decimal("0.076"), Decimal("1.924")),
    8: (Decimal("0.373"), Decimal("0.136"), Decimal("1.864")),
    9: (Decimal("0.337"), Decimal("0.184"), Decimal("1.816")),
    10: (Decimal("0.308"), Decimal("0.223"), Decimal("1.777")),
}


@C("mean sigma lambda_bp:bp limit_width=3")
def ewma_control_limit(values: Values) -> dict[str, object]:
    """Steady-state EWMA control limits at a stated smoothing constant.

    Small lambda weights history heavily and detects small sustained
    shifts; lambda of one is the Shewhart chart. The EWMA standard
    deviation is sigma times sqrt(lambda / (2 - lambda)).
    """
    mean = d(values, "mean")
    sigma = positive(values, "sigma")
    smoothing = bp_frac(values, "lambda_bp")
    width = d(values, "limit_width")
    if smoothing == 0:
        raise unusable("bad_lambda", "lambda_bp must be above zero")
    if width == 0:
        raise unusable("out_of_range", "limit_width must be positive", field="limit_width")
    sigma_ewma = sigma * (smoothing / (2 - smoothing)).sqrt()
    half_width = width * sigma_ewma
    if smoothing <= Decimal("0.2"):
        ewma_control_verdict = "sensitive_chart"
    elif smoothing >= Decimal("0.5"):
        ewma_control_verdict = "responsive_chart"
    else:
        ewma_control_verdict = "balanced_chart"
    return {
        "sigma_ewma": v.quantize(sigma_ewma, "0.0001"),
        "half_width": v.quantize(half_width),
        "upper_control_limit": v.quantize(mean + half_width),
        "lower_control_limit": v.quantize(mean - half_width),
        "verdict": ewma_control_verdict,
    }


@C("subgroup_size:i grand_mean mean_range")
def xbar_r_limits(values: Values) -> dict[str, object]:
    """X-bar and R chart limits from declared subgroup constants."""
    size = i(values, "subgroup_size")
    mean = d(values, "grand_mean")
    mean_range = positive(values, "mean_range")
    constants = XBAR_R_CONSTANTS.get(size)
    if constants is None:
        raise unusable("unsupported_subgroup", "subgroup_size must be between 2 and 10")
    a2, d3, d4 = constants
    xbar_r_margin = a2 * mean_range
    return {
        "subgroup_size": size,
        "a2": str(a2),
        "d3": str(d3),
        "d4": str(d4),
        "xbar_upper_limit": v.quantize(mean + xbar_r_margin),
        "xbar_lower_limit": v.quantize(mean - xbar_r_margin),
        "r_upper_limit": v.quantize(d4 * mean_range),
        "r_lower_limit": v.quantize(d3 * mean_range),
        "verdict": "limits_stated",
    }


@C("lot_size:i sample_size:i defect_bp:bp accept_no:i")
def defect_escape_probability(values: Values) -> dict[str, object]:
    """Expected defects escaping in the unsampled part of an accepted lot.

    Acceptance probability is Poisson at the stated true defect
    rate. Escapes are the expected defects among unsampled pieces,
    weighted by the chance the lot is accepted at all.
    """
    lot = positive_int(values, "lot_size")
    sample = positive_int(values, "sample_size")
    defect_escape_rate = bp_frac(values, "defect_bp")
    accept = i(values, "accept_no")
    if sample > lot:
        raise unusable("bad_sample", "sample_size cannot exceed lot_size")
    if accept >= sample:
        raise unusable("bad_accept", "accept_no must be below sample_size")
    acceptance = poisson_acceptance(sample, accept, defect_escape_rate)
    unsampled = lot - sample
    expected_escaped = Decimal(unsampled) * defect_escape_rate * acceptance
    if expected_escaped >= 10:
        defect_escape_verdict = "high_escape_risk"
    elif expected_escaped >= 1:
        defect_escape_verdict = "escape_expected"
    else:
        defect_escape_verdict = "contained"
    return {
        "lambda": v.quantize(Decimal(sample) * defect_escape_rate, "0.0001"),
        "acceptance_probability_pct": v.quantize(acceptance * 100),
        "unsampled_pieces": unsampled,
        "expected_defects_in_lot": v.quantize(Decimal(lot) * defect_escape_rate),
        "expected_escaped_defects": v.quantize(expected_escaped),
        "verdict": defect_escape_verdict,
    }


@C(
    "open_pieces:i minutes_per_piece operators:i shift_minutes:i=480"
    " efficiency_bp:bp=8000 target_days:i"
)
def rework_capacity_plan(values: Values) -> dict[str, object]:
    """Operator-days and headcount to clear a rework queue by a target."""
    rework_capacity_pieces = i(values, "open_pieces")
    minutes = positive(values, "minutes_per_piece")
    rework_capacity_operators = positive_int(values, "operators")
    shift = positive_int(values, "shift_minutes")
    efficiency = bp_frac(values, "efficiency_bp")
    target_days = positive_int(values, "target_days")
    if efficiency == 0:
        raise unusable("bad_efficiency", "efficiency_bp must be above zero")
    work_minutes = Decimal(rework_capacity_pieces) * minutes
    effective = Decimal(shift) * efficiency
    capacity_per_day = Decimal(rework_capacity_operators) * effective / minutes
    days_to_clear = work_minutes / (Decimal(rework_capacity_operators) * effective)
    required = ceil(work_minutes / (Decimal(target_days) * effective))
    return {
        "work_minutes": v.quantize(work_minutes, "1"),
        "effective_minutes_per_operator_day": v.quantize(effective, "1"),
        "capacity_pieces_per_day": v.quantize(capacity_per_day),
        "days_to_clear": v.quantize(days_to_clear),
        "operators_required_for_target": required,
        "verdict": "capacity_short" if rework_capacity_operators < required else "capacity_ok",
    }


@C(
    "lots_per_day:i sample_size:i minutes_per_piece shift_minutes:i=480"
    " utilisation_bp:bp=8000 available_inspectors:i"
)
def inspection_staffing(values: Values) -> dict[str, object]:
    """Inspectors required for the daily lot and sample load."""
    lots = i(values, "lots_per_day")
    sample = positive_int(values, "sample_size")
    minutes = positive(values, "minutes_per_piece")
    shift = positive_int(values, "shift_minutes")
    utilisation = bp_frac(values, "utilisation_bp")
    available = i(values, "available_inspectors")
    if utilisation == 0:
        raise unusable("bad_utilisation", "utilisation_bp must be above zero")
    inspection_staffing_pieces = lots * sample
    inspection_minutes = Decimal(inspection_staffing_pieces) * minutes
    effective = Decimal(shift) * utilisation
    required = ceil(inspection_minutes / effective) if inspection_minutes else 0
    return {
        "pieces_per_day": inspection_staffing_pieces,
        "inspection_minutes_per_day": v.quantize(inspection_minutes, "1"),
        "effective_minutes_per_inspector": v.quantize(effective, "1"),
        "inspectors_required": required,
        "minutes_per_available_inspector": (
            v.quantize(inspection_minutes / available, "1") if available else None
        ),
        "verdict": "staffing_short" if available < required else "staffed",
    }


@C(
    "prevention_cents:i appraisal_cents:i internal_failure_cents:i"
    " external_failure_cents:i revenue_cents:i"
)
def quality_cost_ratio(values: Values) -> dict[str, object]:
    """Cost of quality split: conformance spend against failure cost."""
    prevention = i(values, "prevention_cents")
    appraisal = i(values, "appraisal_cents")
    internal = i(values, "internal_failure_cents")
    external = i(values, "external_failure_cents")
    revenue = positive_int(values, "revenue_cents")
    conformance = prevention + appraisal
    failure = internal + external
    quality_cost_total = conformance + failure
    if quality_cost_total == 0:
        raise unusable("no_quality_cost", "at least one quality cost must be stated")
    failure_share = pct(Decimal(failure), Decimal(quality_cost_total))
    prevention_share = pct(Decimal(prevention), Decimal(quality_cost_total))
    if failure_share > 50:
        quality_cost_verdict = "failure_dominated"
    elif prevention_share < 10:
        quality_cost_verdict = "prevention_light"
    else:
        quality_cost_verdict = "balanced_quality_spend"
    return {
        "conformance_cents": conformance,
        "failure_cents": failure,
        "total_quality_cost_cents": quality_cost_total,
        "failure_share_pct": failure_share,
        "prevention_share_pct": prevention_share,
        "appraisal_share_pct": pct(Decimal(appraisal), Decimal(quality_cost_total)),
        "total_pct_of_revenue": pct(Decimal(quality_cost_total), Decimal(revenue)),
        "verdict": quality_cost_verdict,
    }


QUALITY_ANALYTICS_CALCS: tuple[Calc, ...] = C.calcs
