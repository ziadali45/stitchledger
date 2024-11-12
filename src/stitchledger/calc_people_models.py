"""People-model arithmetic: flexibility, wage cost and turnover.

Labour is the largest conversion cost in garment making and the
least fungible: an operator certified on one operation cannot cover
another. These calculators price flexibility, absence and churn
from stated counts instead of assuming operators interchange freely.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, bp_frac, ceil, grouped, int_list, pct, positive_int
from stitchledger.errors import unusable

C = grouped("production")


@C("operators_per_operation:t operations:i")
def multi_skill_flexibility(values: Values) -> dict[str, object]:
    """Coverage depth of certified operators across line operations.

    The list names certified operators per operation; single-covered
    operations stop the line on one absence, so their share is the
    flexibility risk, and mean depth says how much rotation the line
    can absorb during style changeovers.
    """
    coverage = int_list(values, "operators_per_operation")
    operations = positive_int(values, "operations")
    if len(coverage) != operations:
        raise unusable(
            "length_mismatch",
            f"operators_per_operation has {len(coverage)} entries for {operations} operations",
        )
    if any(count < 0 for count in coverage):
        raise unusable("out_of_range", "coverage counts cannot be negative")
    single = sum(1 for count in coverage if count == 1)
    uncovered = sum(1 for count in coverage if count == 0)
    mean_depth = Decimal(sum(coverage)) / operations
    return {
        "operations": operations,
        "mean_coverage_depth": v.quantize(mean_depth, "0.0001"),
        "single_covered": single,
        "uncovered": uncovered,
        "single_covered_pct": pct(Decimal(single), Decimal(operations)),
        "verdict": "uncovered_present"
        if uncovered
        else "fragile"
        if single * 4 > operations
        else "flexible",
    }


@C("monthly_wage_cents:i attended_minutes:i efficiency_bp:bp")
def wage_per_earned_minute(values: Values) -> dict[str, object]:
    """Labour cost per earned standard minute at stated efficiency.

    Wages buy attended minutes; only the efficient share becomes
    earned SMV minutes that costing can charge to a garment. The gap
    between the two rates is the efficiency tax on every quote.
    """
    wage = Decimal(positive_int(values, "monthly_wage_cents"))
    attended = Decimal(positive_int(values, "attended_minutes"))
    efficiency = bp_frac(values, "efficiency_bp")
    if not 0 < efficiency <= 1:
        raise unusable("out_of_range", "efficiency_bp must be inside 1..10000")
    attended_rate = wage / attended
    earned_rate = wage / (attended * efficiency)
    return {
        "attended_rate_cents": v.quantize(attended_rate, "0.0001"),
        "earned_rate_cents": v.quantize(earned_rate, "0.0001"),
        "efficiency_tax_pct": pct(earned_rate - attended_rate, attended_rate),
        "earned_minutes": v.quantize(attended * efficiency),
        "verdict": "efficiency_costly" if efficiency < Decimal("0.7") else "efficiency_ok",
    }


@C("operators:i leavers_per_year:i replacement_cost_cents:i training_days:i daily_output:i")
def operator_churn_cost(values: Values) -> dict[str, object]:
    """Annual cost of operator churn: replacement spend plus lost output.

    Each leaver costs recruitment and training cash and a training
    period at partial output, valued here in pieces so production and
    finance see the same churn bill in their own units.
    """
    operators = positive_int(values, "operators")
    leavers = positive_int(values, "leavers_per_year")
    replacement = Decimal(positive_int(values, "replacement_cost_cents"))
    training_days = positive_int(values, "training_days")
    daily_output = positive_int(values, "daily_output")
    churn_rate = Decimal(leavers) / operators
    cash_cost = replacement * leavers
    # Trainees average half output across the training window.
    lost_pieces = Decimal(leavers * training_days * daily_output) / 2
    return {
        "churn_pct": pct(Decimal(leavers), Decimal(operators)),
        "replacement_cash_cents": ceil(cash_cost),
        "lost_pieces_training": v.quantize(lost_pieces),
        "cost_per_operator_cents": ceil(cash_cost / operators),
        "verdict": "churn_high" if churn_rate > Decimal("0.25") else "churn_managed",
    }


@C("operators:i supervisors:i lines:i")
def supervision_span(values: Values) -> dict[str, object]:
    """Operators per supervisor against the span a line can absorb.

    Beyond roughly thirty operators a supervisor stops coaching and
    starts firefighting; the board also names supervisors per line,
    because a shared supervisor across lines is not the same cover
    as one standing on the line.
    """
    operators = positive_int(values, "operators")
    supervisors = positive_int(values, "supervisors")
    lines = positive_int(values, "lines")
    span = Decimal(operators) / supervisors
    per_line = Decimal(supervisors) / lines
    return {
        "operators_per_supervisor": v.quantize(span),
        "supervisors_per_line": v.quantize(per_line, "0.0001"),
        "operators_per_line": v.quantize(Decimal(operators) / lines),
        "verdict": "span_wide" if span > 30 else "span_ok",
    }


PEOPLE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
