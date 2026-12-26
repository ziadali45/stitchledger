"""People-model arithmetic: flexibility, wage cost and turnover.

Labour is the largest conversion cost in garment making and the
least fungible: an operator certified on one operation cannot cover
another. These calculators price flexibility, absence and churn
from stated counts instead of assuming operators interchange freely.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, ceil, model_rows, pct
from stitchledger.engine import production as C
from stitchledger.errors import fail, out_of_range


@C("operators_per_operation:t operations:i")
def multi_skill_flexibility(values: Values) -> CalcResult:
    """Coverage depth of certified operators across line operations.

    The list names certified operators per operation; single-covered
    operations stop the line on one absence, so their share is the
    flexibility risk, and mean depth says how much rotation the line
    can absorb during style changeovers.
    """
    coverage = values.int_list("operators_per_operation")
    operations = values.positive_int("operations")
    if len(coverage) != operations:
        fail(
            "length_mismatch",
            f"operators_per_operation has {len(coverage)} entries for {operations} operations",
        )
    if any(count < 0 for count in coverage):
        raise out_of_range("coverage counts cannot be negative")
    single = sum(1 for count in coverage if count == 1)
    uncovered = sum(1 for count in coverage if count == 0)
    mean_depth = Decimal(sum(coverage)) / operations
    return (
        "uncovered_present" if uncovered else "fragile" if single * 4 > operations else "flexible",
        {
            "operations": operations,
            "mean_coverage_depth": v.quantize(mean_depth, "0.0001"),
            "single_covered": single,
            "uncovered": uncovered,
            "single_covered_pct": pct(Decimal(single), Decimal(operations)),
        },
    )


@C(
    "base_pieces_per_hour overtime_hours fatigue_bp_per_hour:bp=400 "
    "premium_bp:bp=5000 wage_cents_per_hour:i"
)
def overtime_output_curve(values: Values) -> CalcResult:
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
        raise out_of_range("overtime_hours above 8 is not planned")
    whole_hours = int(overtime_output_hours)
    overtime_output_pieces = Decimal(0)
    for hour in range(whole_hours):
        overtime_output_pieces += base_rate * (1 - fatigue * hour)
    fraction = overtime_output_hours - whole_hours
    if fraction:
        overtime_output_pieces += base_rate * (1 - fatigue * whole_hours) * fraction
    if overtime_output_pieces <= 0:
        raise out_of_range("fatigue rate drives overtime output to zero")
    pay = wage * (1 + premium) * overtime_output_hours
    last_rate = base_rate * (1 - fatigue * max(whole_hours - 1, 0))
    return (
        "overtime_dear" if pay / overtime_output_pieces > wage / base_rate * 2 else "overtime_ok",
        {
            "overtime_pieces": v.quantize(overtime_output_pieces),
            "overtime_pay_cents": ceil(pay),
            "cost_per_piece_cents": v.quantize(pay / overtime_output_pieces),
            "last_hour_rate": v.quantize(last_rate),
            "straight_cost_per_piece_cents": v.quantize(wage / base_rate),
        },
    )


_PEOPLE_ROWS_1 = model_rows(
    "production",
    "absence-day-cost|operators:i absence_bp:bp daily_output_per_operator:i "
    "cover_cost_cents_per_day:i|absence_day_operators:positive_int,absence:bp_frac,"
    "output_each:positive,cover_cost:positive_int+dec|!2:out_of_range:absence_bp must "
    "be inside 1..9999:absence_bp:not 0 < absence < 1;"
    "expected_absent=Decimal(absence_day_operators) * absence;lost=expected_absent * "
    "output_each|absence_high absence_managed absence > Decimal('0.08')|"
    "expected_absent~;lost_pieces_per_day~=lost;"
    "cover_spend_cents_per_day=ceil(expected_absent * cover_cost);"
    "absence_pct=pct(absence, Decimal(1))|Expected daily cost of absence: lost pieces "
    "plus cover spend.",
    "uniform-returns-recovery|returned_sets:i issued_sets:i reusable_bp:bp|"
    "returned:nonnegative_int,issued:positive_int,reusable:integer|recovered=returned "
    "* reusable // 10000|returns_strong returns_weak returned * 2 >= issued|"
    "return_rate_pct=pct(Decimal(returned), Decimal(issued));recovered_sets=recovered|"
    "Returned uniform sets recovered for reissue at the reusable share.",
    "supervision-span|operators:i supervisors:i lines:i|"
    "supervision_span_operators:positive_int,supervisors:positive_int,"
    "lines:positive_int|span=Decimal(supervision_span_operators) / supervisors;"
    "per_line=Decimal(supervisors) / lines|span_wide span_ok span > 30|"
    "operators_per_supervisor~=span;supervisors_per_line~0.0001=per_line;"
    "operators_per_line~=Decimal(supervision_span_operators) / lines|Operators per "
    "supervisor against the span a line can absorb.~Beyond roughly thirty operators a "
    "supervisor stops coaching and starts firefighting, the board also names "
    "supervisors per line, because a shared supervisor across lines is not the same "
    "cover as one standing on the line.",
    "uniform-issue-plan|wearers:i sets_per_wearer:i spare_bp:bp=0|wearers:positive_int,"
    "sets:positive_int,spare:integer|issued=wearers * sets;spares=ceil(Decimal(issued) "
    "* spare / 10000)|issue_with_spares issue_exact spares|issued_sets=issued;"
    "spare_sets=spares;total_sets=issued + spares|Uniform sets to issue from wearer "
    "count, sets each and spare cover..",
    "uniform-service-life|laundry_cycles:i rated_cycles:i garments:i|"
    "cycles:positive_int,rated:positive_int,garments:positive_int|-|"
    "uniform_end_of_life uniform_in_service cycles >= rated|"
    "life_used_pct=pct(Decimal(cycles), Decimal(rated));cycles_remaining=rated - "
    "cycles;fleet_cycles=cycles * garments|Laundry cycles consumed against rated life "
    "across the issued fleet..",
    "logo-embroidery-time|embroidery_stitches:i machines:i stitches_per_minute:i|"
    "stitches:positive_int,machines:positive_int,speed:positive_int|"
    "minutes=Decimal(stitches) / speed|logo_dense logo_standard stitches > 10000|"
    "minutes_per_logo~0.01=minutes;logos_per_hour~0.1=Decimal(60) * machines / minutes|"
    "Embroidery minutes per logo and per machine-hour of output..",
    "name-tape-requirement|name_tape_metres garments:i waste_bp:bp=0|metres:positive,"
    "garments:positive_int,waste:integer|gross=metres * garments * (1 + Decimal(waste) "
    "/ 10000)|tape_bulk tape_standard gross > 500|net_metres~0.1=metres * garments;"
    "gross_metres~0.1=gross|Name-tape metres for the issue, waste included..",
    "uniform-replacement-budget|replacement_bp:bp fleet_sets:i unit_cost:m|"
    "rate:integer,fleet:positive_int,unit:integer|replacements=ceil(Decimal(fleet) * "
    "rate / 10000)|replacement_heavy replacement_standard rate > 3000|"
    "replacement_sets=replacements;budget_cents=replacements * unit|Annual replacement "
    "sets and budget from fleet size and wear rate..",
    "uniform-fitting-capacity|fit_sessions:i wearers:i minutes_per_session|"
    "sessions:positive_int,wearers:positive_int,minutes:positive|-|fitting_tight "
    "fitting_planned wearers > sessions * 20|wearers_per_session~0.1=Decimal(wearers) "
    "/ sessions;total_minutes~0.1=minutes * sessions|Fitting-session capacity against "
    "the wearer population..",
    "trainee-ramp-output|target_pieces_per_day ramp_weeks:i start_bp:bp=4000|"
    "target:positive,weeks:positive_int,start:bp_frac|!2:out_of_range:start_bp must be "
    "inside 1..9999:start_bp:not 0 < start < 1;trainee_ramp_days=weeks * 5;"
    "average_share=(start + 1) / 2;produced=target * trainee_ramp_days * average_share;"
    "mature=target * trainee_ramp_days|ramp_long ramp_standard weeks > 8|"
    "ramp_days=trainee_ramp_days;average_efficiency_pct=pct(average_share, Decimal(1));"
    "trainee_pieces~=produced;mature_pieces~=mature;shortfall_pieces~=mature - "
    "produced|Pieces a trainee produces across a linear ramp to target "
    "output.~Efficiency climbs linearly from the stated start share to full target "
    "over the ramp weeks, five days a week. The shortfall against a mature operator is "
    "the capacity planning must not promise from a new hire's first month.",
    "wage-per-earned-minute|monthly_wage_cents:i attended_minutes:i efficiency_bp:bp|"
    "wage:positive_int+dec,attended:positive_int+dec,efficiency:bp_frac|"
    "!2:out_of_range:efficiency_bp must be inside 1..10000::not 0 < efficiency <= 1;"
    "attended_rate=wage / attended;earned_rate=wage / (attended * efficiency)|"
    "efficiency_costly efficiency_ok efficiency < Decimal('0.7')|"
    "attended_rate_cents~0.0001=attended_rate;earned_rate_cents~0.0001=earned_rate;"
    "efficiency_tax_pct=pct(earned_rate - attended_rate, attended_rate);"
    "earned_minutes~=attended * efficiency|Labour cost per earned standard minute at "
    "stated efficiency.~Wages buy attended minutes, only the efficient share becomes "
    "earned SMV minutes that costing can charge to a garment. The gap between the two "
    "rates is the efficiency tax on every quote.",
    "operator-churn-cost|operators:i leavers_per_year:i replacement_cost_cents:i "
    "training_days:i daily_output:i|operator_churn_operators:positive_int,"
    "leavers:positive_int,replacement:positive_int+dec,training_days:positive_int,"
    "daily_output:positive_int|churn_rate=Decimal(leavers) / operator_churn_operators;"
    "cash_cost=replacement * leavers;lost_pieces=Decimal(leavers * training_days * "
    "daily_output) / 2|churn_high churn_managed churn_rate > Decimal('0.25')|"
    "churn_pct=pct(Decimal(leavers), Decimal(operator_churn_operators));"
    "replacement_cash_cents=ceil(cash_cost);lost_pieces_training~=lost_pieces;"
    "cost_per_operator_cents=ceil(cash_cost / operator_churn_operators)|Annual cost of "
    "operator churn: replacement spend plus lost output.~Each leaver costs recruitment "
    "and training cash and a training period at partial output, valued here in pieces "
    "so production and finance see the same churn bill in their own units.",
    "skill-premium-mix|grade_counts:t grade_wages_cents:t|counts:int_list,"
    "wages:int_list|grades=paired_lengths(counts, wages, "
    "'grade_counts/grade_wages_cents');headcount=sum(counts);!2:out_of_range:grade "
    "counts must total positive with positive wages::headcount <= 0 or any((count < 0 "
    "for count in counts)) or any((wage <= 0 for wage in wages));"
    "wage_bill=sum((counts[slot] * wages[slot] for slot in range(grades)));"
    "blended=Decimal(wage_bill) / headcount;entry_wage=Decimal(min(wages));"
    "premium_bill=wage_bill - entry_wage * headcount|skill_heavy entry_heavy "
    "premium_bill * 4 > wage_bill|grades;headcount;wage_bill_cents=wage_bill;"
    "blended_wage_cents=ceil(blended);premium_share_pct=pct(premium_bill, "
    "Decimal(wage_bill))|Blended wage of a grade mix and the premium over the lowest "
    "grade.~Counts and monthly wages per grade blend to one average wage, the premium "
    "share says how much of the wage bill buys skill above the entry grade, which "
    "training plans should move.",
    "uniform-size-curve|size_counts:t total_wearers:i|counts:int_list,"
    "wearers:positive_int|!2:out_of_range:size_counts entries must be "
    "non-negative::any((count < 0 for count in counts)) or not counts|curve_balanced "
    "curve_unreconciled sum(counts) == wearers|sizes_offered=len(counts);"
    "counted_wearers=sum(counts);largest_share_pct=pct(Decimal(max(counts)), "
    "Decimal(wearers))|Largest size share of the wearer population from the size "
    "curve..",
)

PEOPLE_MODEL_CALCS = calcs_from(__name__) + _PEOPLE_ROWS_1
