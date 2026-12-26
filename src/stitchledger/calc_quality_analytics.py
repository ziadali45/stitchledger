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
from stitchledger.engine import CalcResult, Values, calcs_from, model_rows, pct
from stitchledger.engine import quality as C
from stitchledger.errors import fail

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


@C("subgroup_size:i grand_mean mean_range")
def xbar_r_limits(values: Values) -> CalcResult:
    """X-bar and R chart limits from declared subgroup constants."""
    size = values.integer("subgroup_size")
    mean = values.decimal("grand_mean")
    mean_range = values.positive("mean_range")
    constants = XBAR_R_CONSTANTS.get(size)
    if constants is None:
        fail("unsupported_subgroup", "subgroup_size must be between 2 and 10")
    a2, d3, d4 = constants
    xbar_r_margin = a2 * mean_range
    return "limits_stated", {
        "subgroup_size": size,
        "a2": str(a2),
        "d3": str(d3),
        "d4": str(d4),
        "xbar_upper_limit": v.quantize(mean + xbar_r_margin),
        "xbar_lower_limit": v.quantize(mean - xbar_r_margin),
        "r_upper_limit": v.quantize(d4 * mean_range),
        "r_lower_limit": v.quantize(d3 * mean_range),
    }


_QUALITY_ANALYTICS_ROWS_1 = model_rows(
    "quality",
    "ewma-control-limit|mean sigma lambda_bp:bp limit_width=3|"
    "mean:decimal:mean,sigma:positive:sigma,smoothing:bp_frac:lambda_bp,"
    "width:decimal:limit_width|!2:bad_lambda:lambda_bp must be above zero::smoothing == 0;"
    "!2:out_of_range:limit_width must be positive:limit_width:width == 0;"
    "sigma_ewma=sigma * (smoothing / (2 - smoothing)).sqrt();half_width=width * sigma_ewma|"
    "='sensitive_chart' if smoothing <= Decimal('0.2') else 'responsive_chart' if "
    "smoothing >= Decimal('0.5') else 'balanced_chart'|"
    "sigma_ewma=v.quantize(sigma_ewma, '0.0001');half_width=v.quantize(half_width);"
    "upper_control_limit=v.quantize(mean + half_width);"
    "lower_control_limit=v.quantize(mean - half_width)|"
    "Steady-state EWMA control limits at a stated smoothing constant.",
    "defect-escape-probability|lot_size:i sample_size:i defect_bp:bp accept_no:i|"
    "lot:positive_int:lot_size,sample:positive_int:sample_size,rate:bp_frac:defect_bp,"
    "accept:integer:accept_no|!2:bad_sample:sample_size cannot exceed lot_size::sample > lot;"
    "!2:bad_accept:accept_no must be below sample_size::accept >= sample;"
    "acceptance=poisson_acceptance(sample, accept, rate);unsampled=lot - sample;"
    "expected_escaped=Decimal(unsampled) * rate * acceptance|"
    "='high_escape_risk' if expected_escaped >= 10 else 'escape_expected' if "
    "expected_escaped >= 1 else 'contained'|"
    "lambda=v.quantize(Decimal(sample) * rate, '0.0001');"
    "acceptance_probability_pct=v.quantize(acceptance * 100);unsampled_pieces=unsampled;"
    "expected_defects_in_lot=v.quantize(Decimal(lot) * rate);"
    "expected_escaped_defects=v.quantize(expected_escaped)|"
    "Expected defects escaping in the unsampled part of an accepted lot.",
    "rework-capacity-plan|"
    "open_pieces:i minutes_per_piece operators:i shift_minutes:i=480 efficiency_bp:bp=8000 "
    "target_days:i|"
    "rework_capacity_pieces:integer:open_pieces,minutes:positive:minutes_per_piece,"
    "rework_capacity_operators:positive_int:operators,shift:positive_int:shift_minutes,"
    "efficiency:bp_frac:efficiency_bp,target_days:positive_int:target_days|"
    "!2:bad_efficiency:efficiency_bp must be above zero::efficiency == 0;"
    "work_minutes=Decimal(rework_capacity_pieces) * minutes;"
    "effective=Decimal(shift) * efficiency;"
    "capacity_per_day=Decimal(rework_capacity_operators) * effective / minutes;"
    "days_to_clear=work_minutes / (Decimal(rework_capacity_operators) * effective);"
    "required=ceil(work_minutes / (Decimal(target_days) * effective))|"
    "capacity_short capacity_ok rework_capacity_operators < required|"
    "work_minutes=v.quantize(work_minutes, '1');"
    "effective_minutes_per_operator_day=v.quantize(effective, '1');"
    "capacity_pieces_per_day=v.quantize(capacity_per_day);"
    "days_to_clear=v.quantize(days_to_clear);operators_required_for_target=required|"
    "Operator-days and headcount to clear a rework queue by a target.",
    "inspection-staffing|"
    "lots_per_day:i sample_size:i minutes_per_piece shift_minutes:i=480 "
    "utilisation_bp:bp=8000 available_inspectors:i|"
    "lots:integer:lots_per_day,sample:positive_int:sample_size,"
    "minutes:positive:minutes_per_piece,shift:positive_int:shift_minutes,"
    "utilisation:bp_frac:utilisation_bp,available:integer:available_inspectors|"
    "!2:bad_utilisation:utilisation_bp must be above zero::utilisation == 0;"
    "inspection_staffing_pieces=lots * sample;"
    "inspection_minutes=Decimal(inspection_staffing_pieces) * minutes;"
    "effective=Decimal(shift) * utilisation;"
    "required=ceil(inspection_minutes / effective) if inspection_minutes else 0|"
    "staffing_short staffed available < required|pieces_per_day=inspection_staffing_pieces;"
    "inspection_minutes_per_day=v.quantize(inspection_minutes, '1');"
    "effective_minutes_per_inspector=v.quantize(effective, '1');inspectors_required=required;"
    "minutes_per_available_inspector=v.quantize(inspection_minutes / available, '1') if "
    "available else None|"
    "Inspectors required for the daily lot and sample load.",
)


@C(
    "prevention_cents:i appraisal_cents:i internal_failure_cents:i"
    " external_failure_cents:i revenue_cents:i"
)
def quality_cost_ratio(values: Values) -> CalcResult:
    """Cost of quality split: conformance spend against failure cost."""
    prevention = values.integer("prevention_cents")
    appraisal = values.integer("appraisal_cents")
    internal = values.integer("internal_failure_cents")
    external = values.integer("external_failure_cents")
    revenue = values.positive_int("revenue_cents")
    conformance = prevention + appraisal
    failure = internal + external
    quality_cost_total = conformance + failure
    if quality_cost_total == 0:
        fail("no_quality_cost", "at least one quality cost must be stated")
    failure_share = pct(Decimal(failure), Decimal(quality_cost_total))
    prevention_share = pct(Decimal(prevention), Decimal(quality_cost_total))
    if failure_share > 50:
        quality_cost_verdict = "failure_dominated"
    elif prevention_share < 10:
        quality_cost_verdict = "prevention_light"
    else:
        quality_cost_verdict = "balanced_quality_spend"
    return quality_cost_verdict, {
        "conformance_cents": conformance,
        "failure_cents": failure,
        "total_quality_cost_cents": quality_cost_total,
        "failure_share_pct": failure_share,
        "prevention_share_pct": prevention_share,
        "appraisal_share_pct": pct(Decimal(appraisal), Decimal(quality_cost_total)),
        "total_pct_of_revenue": pct(Decimal(quality_cost_total), Decimal(revenue)),
    }


QUALITY_ANALYTICS_CALCS = calcs_from(__name__) + _QUALITY_ANALYTICS_ROWS_1
