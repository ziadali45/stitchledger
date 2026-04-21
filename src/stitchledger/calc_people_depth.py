"""People depth: rosters, tenure, training seats and leave cover.

Headcount totals hide where a line actually breaks: the one week
the roster dips, the tenure cliff behind a stable average, the
training queue that outruns its seats. Each model states its list
or count inputs and answers in exact Decimal people, weeks or
percents, with the verdict threshold declared in the body.
"""

from __future__ import annotations

from decimal import Decimal
from itertools import pairwise

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, ceil, paired_lengths, pct
from stitchledger.engine import production as C
from stitchledger.errors import out_of_range


@C("required:t present:t")
def roster_gap_ladder(values: Values) -> CalcResult:
    """Daily roster requirement against who actually presents.

    Shortfall is summed only over short days, so a surplus on
    Monday cannot paper over Thursday; the worst day and the
    count of fully covered days say whether the gap is a pattern
    or one bad morning.
    """
    required = values.int_list("required")
    present = values.int_list("present")
    days = paired_lengths(required, present, "required/present")
    if any(need <= 0 for need in required):
        raise out_of_range("required entries must be positive", field="required")
    gaps = [need - here for need, here in zip(required, present, strict=True)]
    shortfall = sum(gap for gap in gaps if gap > 0)
    covered = sum(1 for gap in gaps if gap <= 0)
    fill = pct(Decimal(sum(present)), Decimal(sum(required)))
    if shortfall == 0:
        verdict = "roster_covered"
    elif fill >= 95:
        verdict = "roster_thin"
    else:
        verdict = "roster_short"
    return verdict, { "days": days,
        "required_total": sum(required),
        "present_total": sum(present),
        "shortfall_operator_days": shortfall,
        "worst_gap": max(gaps),
        "covered_days": covered,
        "fill_pct": fill,
    }


@C("tenure_months:t headcount:i")
def tenure_mix_profile(values: Values) -> CalcResult:
    """Tenure spread behind the headcount: new, settled, veteran.

    A mean tenure can look healthy while a third of the floor is
    inside its first six months; the band shares and the median
    separate a stable crew from one churning under a few veterans.
    """
    tenure = values.int_list("tenure_months")
    headcount = values.positive_int("headcount")
    if len(tenure) != headcount:
        raise out_of_range(
            f"tenure_months has {len(tenure)} entries for {headcount} people",
            field="tenure_months",
        )
    ordered = sorted(tenure)
    middle = headcount // 2
    if headcount % 2:
        median = Decimal(ordered[middle])
    else:
        median = (Decimal(ordered[middle - 1]) + ordered[middle]) / 2
    new_joiners = sum(1 for months in tenure if months < 6)
    veterans = sum(1 for months in tenure if months >= 36)
    new_share = pct(Decimal(new_joiners), Decimal(headcount))
    if new_share >= 40:
        verdict = "tenure_churning"
    elif new_share >= 20:
        verdict = "tenure_mixed"
    else:
        verdict = "tenure_settled"
    return verdict, { "headcount": headcount,
        "mean_tenure_months": v.quantize(Decimal(sum(tenure)) / headcount),
        "median_tenure_months": v.quantize(median),
        "new_joiners_under_6m": new_joiners,
        "new_joiner_share_pct": new_share,
        "veterans_36m_plus": veterans,
        "veteran_share_pct": pct(Decimal(veterans), Decimal(headcount)),
    }


@C("trainees:i seats_per_session:i sessions_per_week:i weeks_available:i")
def training_seat_plan(values: Values) -> CalcResult:
    """Training queue against the seats and weeks actually booked.

    Sessions needed round up, because a part-filled last session
    still needs a trainer and a room; slack is stated in whole
    sessions so spare capacity is not overstated as spare weeks.
    """
    trainees = values.positive_int("trainees")
    seats = values.positive_int("seats_per_session")
    weekly = values.positive_int("sessions_per_week")
    weeks = values.positive_int("weeks_available")
    sessions_needed = ceil(Decimal(trainees) / seats)
    sessions_booked = weekly * weeks
    finish_weeks = ceil(Decimal(sessions_needed) / weekly)
    slack = sessions_booked - sessions_needed
    if slack < 0:
        verdict = "seats_short"
    elif slack == 0:
        verdict = "seats_exact"
    else:
        verdict = "seats_covered"
    return verdict, { "trainees": trainees,
        "sessions_needed": sessions_needed,
        "sessions_booked": sessions_booked,
        "slack_sessions": slack,
        "finish_weeks": finish_weeks,
        "last_session_fill": trainees - (sessions_needed - 1) * seats,
        "seat_use_pct": pct(Decimal(trainees), Decimal(sessions_needed * seats)),
    }


@C("new_starters:i experienced_operators:i max_new_per_buddy:i=2")
def buddy_pairing_cover(values: Values) -> CalcResult:
    """New starters against the experienced operators who buddy them.

    A buddy stretched past the stated cap teaches nobody well, so
    buddies required round up and the spare experienced operators
    are stated before anyone assumes the whole floor can absorb
    the intake.
    """
    starters = values.positive_int("new_starters")
    experienced = values.nonnegative_int("experienced_operators")
    cap = values.positive_int("max_new_per_buddy")
    buddies_needed = ceil(Decimal(starters) / cap)
    spare = experienced - buddies_needed
    if spare < 0:
        verdict = "buddies_short"
    elif spare == 0:
        verdict = "buddies_exact"
    else:
        verdict = "buddies_covered"
    return verdict, { "new_starters": starters,
        "buddies_needed": buddies_needed,
        "experienced_operators": experienced,
        "spare_experienced": spare,
        "starters_per_buddy": v.quantize(Decimal(starters) / buddies_needed),
        "intake_share_pct": pct(Decimal(starters), Decimal(starters + experienced)),
    }


@C("leave_per_week:t team_size:i max_absent_bp:bp=2000")
def leave_clash_window(values: Values) -> CalcResult:
    """Planned leave per week against the absence ceiling.

    Leave approved week by week can still stack into one week the
    line cannot run; weeks over the ceiling are counted, not
    averaged away, and the peak week is named by its position.
    """
    leave = values.int_list("leave_per_week")
    team = values.positive_int("team_size")
    ceiling_bp = values.integer("max_absent_bp")
    if any(absent > team for absent in leave):
        raise out_of_range("leave_per_week cannot exceed team_size", field="leave_per_week")
    ceiling = Decimal(team * ceiling_bp) / 10_000
    peak = max(leave)
    over = sum(1 for absent in leave if Decimal(absent) > ceiling)
    if over == 0:
        verdict = "leave_spread"
    elif over == 1:
        verdict = "leave_clash_week"
    else:
        verdict = "leave_clashing"
    return verdict, { "weeks": len(leave),
        "team_size": team,
        "absence_ceiling": v.quantize(ceiling),
        "peak_absent": peak,
        "peak_week": leave.index(peak) + 1,
        "peak_absent_pct": pct(Decimal(peak), Decimal(team)),
        "weeks_over_ceiling": over,
        "total_leave_weeks": sum(leave),
    }



@C("overtime_hours:t")
def overtime_spread_equity(values: Values) -> CalcResult:
    """How overtime hours spread across the operators who worked them.

    The same total can be a shared push or three people carrying
    the month; the largest share and the count past one-and-a-half
    times the mean separate the two before fatigue does.
    """
    hours = values.decimal_list("overtime_hours")
    total = sum(hours, Decimal(0))
    if total <= 0:
        raise out_of_range("overtime_hours must total above zero", field="overtime_hours")
    mean = total / len(hours)
    stretched = sum(1 for entry in hours if entry > mean * Decimal("1.5"))
    largest_share = pct(max(hours), total)
    if largest_share >= 40:
        verdict = "overtime_concentrated"
    elif stretched:
        verdict = "overtime_uneven"
    else:
        verdict = "overtime_shared"
    return verdict, { "operators": len(hours),
        "total_overtime_hours": v.quantize(total),
        "mean_overtime_hours": v.quantize(mean),
        "largest_hours": v.quantize(max(hours)),
        "largest_share_pct": largest_share,
        "operators_past_150pct_mean": stretched,
        "operators_with_none": sum(1 for entry in hours if entry == 0),
    }


@C("skills_per_operator:t operations:i")
def skill_matrix_depth(values: Values) -> CalcResult:
    """Certified skills per operator against the operations to cover.

    Depth is counted per person here, not per operation: a floor
    of single-skill operators cannot rotate whatever the operation
    coverage table claims, and the full-matrix share names how
    many could run any station on the line.
    """
    skills = values.int_list("skills_per_operator")
    operations = values.positive_int("operations")
    if any(count > operations for count in skills):
        raise out_of_range(
            "skills_per_operator cannot exceed operations", field="skills_per_operator"
        )
    operators = len(skills)
    single = sum(1 for count in skills if count <= 1)
    full = sum(1 for count in skills if count == operations)
    single_share = pct(Decimal(single), Decimal(operators))
    if single_share >= 50:
        verdict = "matrix_shallow"
    elif single_share >= 25:
        verdict = "matrix_mixed"
    else:
        verdict = "matrix_deep"
    return verdict, { "operators": operators,
        "operations": operations,
        "mean_skills": v.quantize(Decimal(sum(skills)) / operators),
        "single_skill_operators": single,
        "single_skill_share_pct": single_share,
        "full_matrix_operators": full,
        "matrix_fill_pct": pct(Decimal(sum(skills)), Decimal(operators * operations)),
    }


@C("applicants:i screened:i interviewed:i offers:i joined:i")
def interview_funnel_yield(values: Values) -> CalcResult:
    """Hiring funnel stage yields from application to joining.

    Each stage must not exceed the one before it; the weakest
    conversion is where recruiting effort belongs, and the
    applicants needed per joiner prices the next intake honestly.
    """
    stages = [
        values.positive_int("applicants"),
        values.nonnegative_int("screened"),
        values.nonnegative_int("interviewed"),
        values.nonnegative_int("offers"),
        values.nonnegative_int("joined"),
    ]
    if any(later > earlier for earlier, later in pairwise(stages)):
        raise out_of_range("funnel stages cannot grow", field="screened")
    if stages[-1] == 0:
        raise out_of_range("joined must be positive", field="joined")
    yields = [
        pct(Decimal(later), Decimal(earlier)) if earlier else Decimal(0)
        for earlier, later in pairwise(stages)
    ]
    overall = pct(Decimal(stages[-1]), Decimal(stages[0]))
    if overall >= 10:
        verdict = "funnel_strong"
    elif overall >= 4:
        verdict = "funnel_workable"
    else:
        verdict = "funnel_thin"
    return verdict, { "applicants": stages[0],
        "joined": stages[-1],
        "screen_yield_pct": yields[0],
        "interview_yield_pct": yields[1],
        "offer_yield_pct": yields[2],
        "join_yield_pct": yields[3],
        "overall_yield_pct": overall,
        "applicants_per_joiner": v.quantize(Decimal(stages[0]) / stages[-1]),
    }


@C("advances_cents:t monthly_wage_cents:i cap_bp:bp=3000")
def wage_advance_exposure(values: Values) -> CalcResult:
    """Wage advances outstanding against the per-person ceiling.

    Advances are kindness until payday cannot cover them; the
    count past the stated share of monthly wage and the total
    exposure against one month of the whole wage bill state the
    risk before it becomes a deduction dispute.
    """
    advances = values.int_list("advances_cents")
    wage = values.positive_int("monthly_wage_cents")
    cap_bp = values.integer("cap_bp")
    ceiling = Decimal(wage * cap_bp) / 10_000
    over = sum(1 for amount in advances if Decimal(amount) > ceiling)
    total = sum(advances)
    if over == 0:
        verdict = "advances_within_cap"
    elif over * 4 <= len(advances):
        verdict = "advances_watch"
    else:
        verdict = "advances_exposed"
    return verdict, { "advances": len(advances),
        "total_advances_cents": total,
        "mean_advance_cents": v.quantize(Decimal(total) / len(advances), "1"),
        "ceiling_cents": v.quantize(ceiling, "1"),
        "advances_over_ceiling": over,
        "largest_advance_cents": max(advances),
        "exposure_share_of_wage_bill_pct": pct(
            Decimal(total), Decimal(wage * len(advances))
        ),
    }


@C("headcount:i uptake_bp:bp meals_per_day:i days:i kitchen_capacity:i waste_bp:bp=500")
def canteen_meal_plan(values: Values) -> CalcResult:
    """Canteen meals to cook against uptake, waste and capacity.

    Uptake, not headcount, drives the pot; the waste allowance is
    added before capacity is judged, so a kitchen that only fits
    by cooking exactly to demand reads short, not efficient.
    """
    headcount = values.positive_int("headcount")
    uptake_bp = values.integer("uptake_bp")
    meals_daily = values.positive_int("meals_per_day")
    days = values.positive_int("days")
    capacity = values.positive_int("kitchen_capacity")
    waste_bp = values.integer("waste_bp")
    diners = Decimal(headcount * uptake_bp) / 10_000
    servings = diners * meals_daily * days
    with_waste = servings * (Decimal(10_000 + waste_bp) / 10_000)
    cook = ceil(with_waste)
    daily_cook = ceil(with_waste / days)
    if daily_cook > capacity:
        verdict = "kitchen_short"
    elif daily_cook * 10 >= capacity * 9:
        verdict = "kitchen_tight"
    else:
        verdict = "kitchen_covered"
    return verdict, { "expected_diners": v.quantize(diners),
        "servings": v.quantize(servings),
        "servings_with_waste": cook,
        "daily_cook": daily_cook,
        "kitchen_capacity": capacity,
        "capacity_use_pct": pct(Decimal(daily_cook), Decimal(capacity)),
    }


PEOPLE_DEPTH_CALCS = calcs_from(__name__)
