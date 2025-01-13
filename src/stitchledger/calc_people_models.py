"""People-model arithmetic: flexibility, wage cost and turnover.

Labour is the largest conversion cost in garment making and the
least fungible: an operator certified on one operation cannot cover
another. These calculators price flexibility, absence and churn
from stated counts instead of assuming operators interchange freely.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, paired_lengths, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("production")


@C("operators_per_operation:t operations:i")
def multi_skill_flexibility(values: Values) -> dict[str, object]:
    """Coverage depth of certified operators across line operations.

    The list names certified operators per operation; single-covered
    operations stop the line on one absence, so their share is the
    flexibility risk, and mean depth says how much rotation the line
    can absorb during style changeovers.
    """
    coverage = values.int_list("operators_per_operation")
    operations = values.positive_int("operations")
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
    return verdict_payload(
        "uncovered_present" if uncovered else "fragile" if single * 4 > operations else "flexible",
        operations=operations,
        mean_coverage_depth=v.quantize(mean_depth, "0.0001"),
        single_covered=single,
        uncovered=uncovered,
        single_covered_pct=pct(Decimal(single), Decimal(operations)),
    )


@C("monthly_wage_cents:i attended_minutes:i efficiency_bp:bp")
def wage_per_earned_minute(values: Values) -> dict[str, object]:
    """Labour cost per earned standard minute at stated efficiency.

    Wages buy attended minutes; only the efficient share becomes
    earned SMV minutes that costing can charge to a garment. The gap
    between the two rates is the efficiency tax on every quote.
    """
    wage = Decimal(values.positive_int("monthly_wage_cents"))
    attended = Decimal(values.positive_int("attended_minutes"))
    efficiency = values.bp_frac("efficiency_bp")
    if not 0 < efficiency <= 1:
        raise unusable("out_of_range", "efficiency_bp must be inside 1..10000")
    attended_rate = wage / attended
    earned_rate = wage / (attended * efficiency)
    return verdict_payload(
        "efficiency_costly" if efficiency < Decimal("0.7") else "efficiency_ok",
        attended_rate_cents=v.quantize(attended_rate, "0.0001"),
        earned_rate_cents=v.quantize(earned_rate, "0.0001"),
        efficiency_tax_pct=pct(earned_rate - attended_rate, attended_rate),
        earned_minutes=v.quantize(attended * efficiency),
    )


@C("operators:i leavers_per_year:i replacement_cost_cents:i training_days:i daily_output:i")
def operator_churn_cost(values: Values) -> dict[str, object]:
    """Annual cost of operator churn: replacement spend plus lost output.

    Each leaver costs recruitment and training cash and a training
    period at partial output, valued here in pieces so production and
    finance see the same churn bill in their own units.
    """
    operator_churn_operators = values.positive_int("operators")
    leavers = values.positive_int("leavers_per_year")
    replacement = Decimal(values.positive_int("replacement_cost_cents"))
    training_days = values.positive_int("training_days")
    daily_output = values.positive_int("daily_output")
    churn_rate = Decimal(leavers) / operator_churn_operators
    cash_cost = replacement * leavers
    # Trainees average half output across the training window.
    lost_pieces = Decimal(leavers * training_days * daily_output) / 2
    return verdict_payload(
        "churn_high" if churn_rate > Decimal("0.25") else "churn_managed",
        churn_pct=pct(Decimal(leavers), Decimal(operator_churn_operators)),
        replacement_cash_cents=ceil(cash_cost),
        lost_pieces_training=v.quantize(lost_pieces),
        cost_per_operator_cents=ceil(cash_cost / operator_churn_operators),
    )


@C("operators:i supervisors:i lines:i")
def supervision_span(values: Values) -> dict[str, object]:
    """Operators per supervisor against the span a line can absorb.

    Beyond roughly thirty operators a supervisor stops coaching and
    starts firefighting; the board also names supervisors per line,
    because a shared supervisor across lines is not the same cover
    as one standing on the line.
    """
    supervision_span_operators = values.positive_int("operators")
    supervisors = values.positive_int("supervisors")
    lines = values.positive_int("lines")
    span = Decimal(supervision_span_operators) / supervisors
    per_line = Decimal(supervisors) / lines
    return verdict_payload(
        "span_wide" if span > 30 else "span_ok",
        operators_per_supervisor=v.quantize(span),
        supervisors_per_line=v.quantize(per_line, "0.0001"),
        operators_per_line=v.quantize(Decimal(supervision_span_operators) / lines),
    )


@C(
    "base_pieces_per_hour overtime_hours fatigue_bp_per_hour:bp=400 "
    "premium_bp:bp=5000 wage_cents_per_hour:i"
)
def overtime_output_curve(values: Values) -> dict[str, object]:
    """Marginal pieces and cost of overtime hours under fatigue.

    Each overtime hour produces at a rate decayed by the stated
    fatigue per hour already worked, while pay carries the premium
    from the first minute. The last hour's cost per piece is the
    number that decides whether overtime or subcontracting wins.
    """
    base_rate = values.positive("base_pieces_per_hour")
    overtime_output_hours = values.positive("overtime_hours")
    fatigue = values.bp_frac("fatigue_bp_per_hour")
    premium = values.bp_frac("premium_bp")
    wage = Decimal(values.positive_int("wage_cents_per_hour"))
    if overtime_output_hours > 8:
        raise unusable("out_of_range", "overtime_hours above 8 is not planned")
    whole_hours = int(overtime_output_hours)
    overtime_output_pieces = Decimal(0)
    for hour in range(whole_hours):
        overtime_output_pieces += base_rate * (1 - fatigue * hour)
    fraction = overtime_output_hours - whole_hours
    if fraction:
        overtime_output_pieces += base_rate * (1 - fatigue * whole_hours) * fraction
    if overtime_output_pieces <= 0:
        raise unusable("out_of_range", "fatigue rate drives overtime output to zero")
    pay = wage * (1 + premium) * overtime_output_hours
    last_rate = base_rate * (1 - fatigue * max(whole_hours - 1, 0))
    return verdict_payload(
        "overtime_dear" if pay / overtime_output_pieces > wage / base_rate * 2 else "overtime_ok",
        overtime_pieces=v.quantize(overtime_output_pieces),
        overtime_pay_cents=ceil(pay),
        cost_per_piece_cents=v.quantize(pay / overtime_output_pieces),
        last_hour_rate=v.quantize(last_rate),
        straight_cost_per_piece_cents=v.quantize(wage / base_rate),
    )


@C("target_pieces_per_day ramp_weeks:i start_bp:bp=4000")
def trainee_ramp_output(values: Values) -> dict[str, object]:
    """Pieces a trainee produces across a linear ramp to target output.

    Efficiency climbs linearly from the stated start share to full
    target over the ramp weeks, five days a week. The shortfall
    against a mature operator is the capacity planning must not
    promise from a new hire's first month.
    """
    target = values.positive("target_pieces_per_day")
    weeks = values.positive_int("ramp_weeks")
    start = values.bp_frac("start_bp")
    if not 0 < start < 1:
        raise unusable("out_of_range", "start_bp must be inside 1..9999", field="start_bp")
    trainee_ramp_days = weeks * 5
    average_share = (start + 1) / 2
    produced = target * trainee_ramp_days * average_share
    mature = target * trainee_ramp_days
    return verdict_payload(
        "ramp_long" if weeks > 8 else "ramp_standard",
        ramp_days=trainee_ramp_days,
        average_efficiency_pct=pct(average_share, Decimal(1)),
        trainee_pieces=v.quantize(produced),
        mature_pieces=v.quantize(mature),
        shortfall_pieces=v.quantize(mature - produced),
    )


@C("operators:i absence_bp:bp daily_output_per_operator:i cover_cost_cents_per_day:i")
def absence_day_cost(values: Values) -> dict[str, object]:
    """Expected daily cost of absence: lost pieces plus cover spend.

    Expected absentees are operators times the absence rate; output
    lost is valued in pieces and cover is priced per absentee-day,
    so a floater pool can be compared against doing nothing.
    """
    absence_day_operators = values.positive_int("operators")
    absence = values.bp_frac("absence_bp")
    if not 0 < absence < 1:
        raise unusable("out_of_range", "absence_bp must be inside 1..9999", field="absence_bp")
    output_each = values.positive("daily_output_per_operator")
    cover_cost = Decimal(values.positive_int("cover_cost_cents_per_day"))
    expected_absent = Decimal(absence_day_operators) * absence
    lost = expected_absent * output_each
    return verdict_payload(
        "absence_high" if absence > Decimal("0.08") else "absence_managed",
        expected_absent=v.quantize(expected_absent),
        lost_pieces_per_day=v.quantize(lost),
        cover_spend_cents_per_day=ceil(expected_absent * cover_cost),
        absence_pct=pct(absence, Decimal(1)),
    )


@C("grade_counts:t grade_wages_cents:t")
def skill_premium_mix(values: Values) -> dict[str, object]:
    """Blended wage of a grade mix and the premium over the lowest grade.

    Counts and monthly wages per grade blend to one average wage;
    the premium share says how much of the wage bill buys skill
    above the entry grade, which training plans should move.
    """
    counts = values.int_list("grade_counts")
    wages = values.int_list("grade_wages_cents")
    grades = paired_lengths(counts, wages, "grade_counts/grade_wages_cents")
    headcount = sum(counts)
    if headcount <= 0 or any(count < 0 for count in counts) or any(wage <= 0 for wage in wages):
        raise unusable("out_of_range", "grade counts must total positive with positive wages")
    wage_bill = sum(counts[slot] * wages[slot] for slot in range(grades))
    blended = Decimal(wage_bill) / headcount
    entry_wage = Decimal(min(wages))
    premium_bill = wage_bill - entry_wage * headcount
    return verdict_payload(
        "skill_heavy" if premium_bill * 4 > wage_bill else "entry_heavy",
        grades=grades,
        headcount=headcount,
        wage_bill_cents=wage_bill,
        blended_wage_cents=ceil(blended),
        premium_share_pct=pct(premium_bill, Decimal(wage_bill)),
    )


PEOPLE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
