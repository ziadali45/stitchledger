"""People arithmetic: turnover, fatigue, guarantees, training payback.

Labour cost beyond the wage line: what a leaver really costs, how
output decays across a long shift, the floor a piece-rate system
must guarantee, and when cross-training pays for itself in cover.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, model_rows, pct
from stitchledger.engine import production as C
from stitchledger.errors import fail, out_of_range


@C("shift_hours base_efficiency_bp:bp fatigue_bp_per_hour:bp=150")
def fatigue_factor(values: Values) -> CalcResult:
    """Average efficiency across a shift as fatigue compounds hourly.

    Efficiency decays by the stated basis points each hour after the
    first; the average, not the final hour, prices overtime honestly
    against a fresh shift.
    """
    fatigue_factor_hours = values.decimal("shift_hours")
    if fatigue_factor_hours <= 0 or fatigue_factor_hours > 24:
        raise out_of_range("shift_hours must be between 0 and 24")
    base = values.integer("base_efficiency_bp")
    fatigue = values.integer("fatigue_bp_per_hour")
    whole_hours = int(fatigue_factor_hours)
    efficiencies = [max(base - fatigue * hour, 0) for hour in range(whole_hours)]
    if not efficiencies:
        efficiencies = [base]
    fatigue_factor_average = Decimal(sum(efficiencies)) / len(efficiencies)
    return "fatigue_material" if base - fatigue_factor_average > 500 else "fatigue_minor", {
        "starting_efficiency_bp": base,
        "final_hour_efficiency_bp": efficiencies[-1],
        "average_efficiency_bp": v.quantize(fatigue_factor_average, "1"),
        "output_loss_pct": pct(Decimal(base) - fatigue_factor_average, Decimal(base))
        if base
        else "0.00",
    }


@C("certified_operators:i required_operators:i advanced_operators:i=0")
def skill_coverage_index(values: Values) -> CalcResult:
    """Coverage depth index weighting advanced operators double.

    Two basic operators cover absence; one advanced operator also
    trains and troubleshoots, so depth counts advanced twice against
    the required bench.
    """
    certified = values.integer("certified_operators")
    required = values.positive_int("required_operators")
    advanced = values.integer("advanced_operators")
    if advanced > certified:
        fail("bad_counts", "advanced_operators cannot exceed certified_operators")
    depth = certified + advanced
    index = Decimal(depth) * 100 / required
    if certified <= 1:
        skill_coverage_verdict = "single_point"
    elif index < 100:
        skill_coverage_verdict = "below_bench"
    else:
        skill_coverage_verdict = "covered"
    return skill_coverage_verdict, {
        "weighted_depth": depth,
        "coverage_index_pct": v.quantize(index),
        "shortfall_operators": max(required - certified, 0),
    }


_PEOPLE_MODELS_1 = model_rows("production",
    "turnover-cost|leavers:i hiring_cost_cents:i training_cost_cents:i ramp_weeks:i=6 "
    "weekly_output_cents:i=0|leavers:positive_int:leavers,hiring:integer:hiring_cost_cents,"
    "training:integer:training_cost_cents,ramp_weeks:positive_int:ramp_weeks,"
    "weekly_output:integer:weekly_output_cents|ramp_loss=Decimal(weekly_output) * ramp_weeks / "
    "2;per_leaver=Decimal(hiring + training) + ramp_loss|ramp_dominates cash_costs_dominate "
    "ramp_loss > hiring + training|ramp_loss_cents=v.quantize(ramp_loss, '1');"
    "cost_per_leaver_cents=v.quantize(per_leaver, '1');"
    "total_turnover_cost_cents=v.quantize(per_leaver * leavers, '1')|Full cost of operator "
    "turnover including the ramp-up output gap.~A replacement at half output for the ramp "
    "weeks loses half the weekly output value each week, hiring and training cash costs alone "
    "understate a leaver by that gap.",
    "piece-rate-guarantee|pieces:i rate_cents_per_piece:i guaranteed_cents:i|"
    "piece_rate_pieces:integer:pieces,piece_rate_value:positive_int:rate_cents_per_piece,"
    "guaranteed:positive_int:guaranteed_cents|earned=piece_rate_pieces * piece_rate_value;"
    "top_up=max(guaranteed - earned, 0)|floor_binds rate_clears_floor top_up|"
    "piece_earnings_cents=earned;guaranteed_cents=guaranteed;top_up_cents=top_up;"
    "paid_cents=earned + top_up;pieces_to_clear_guarantee=ceil(Decimal(guaranteed) / "
    "piece_rate_value)|Piece earnings against the guaranteed floor, top-up stated.~The "
    "guarantee is what makes piece rates lawful and retainable, the top-up share shows whether "
    "the rate or the floor is really setting pay.",
    "absenteeism-cost|operators:i absence_bp:bp daily_output_cents:i "
    "cover_cost_cents_per_day:i=0|absenteeism_cost_operators:positive_int:operators,"
    "absence:bp_frac:absence_bp,daily_output:integer:daily_output_cents,"
    "cover_cost:integer:cover_cost_cents_per_day|absent=Decimal(absenteeism_cost_operators) * "
    "absence;lost=Decimal(daily_output) * absence;cover_total=cover_cost * absent|cover_pays "
    "absorb_absence cover_total < lost|expected_absent_operators=v.quantize(absent);"
    "lost_output_cents_per_day=v.quantize(lost, '1');"
    "cover_cost_cents_per_day=v.quantize(cover_total, '1');"
    "net_loss_cents_per_day=v.quantize(lost - cover_total, '1')|Daily output value lost to "
    "absence, net of cover cost..",
    "cross-training-payback|training_cost_cents:i absence_days_covered:i "
    "daily_cover_saving_cents:i|cost:positive_int:training_cost_cents,"
    "cross_training_days:integer:absence_days_covered,"
    "saving:positive_int:daily_cover_saving_cents|total_saving=cross_training_days * saving|"
    "pays_back insurance_only total_saving > cost|total_saving_cents=total_saving;"
    "net_benefit_cents=total_saving - cost;break_even_days=ceil(Decimal(cost) / saving);"
    "payback_multiple=v.quantize(Decimal(total_saving) / cost)|Cross-training cost against "
    "cover savings on absence days..",
)

PEOPLE_CALCS = calcs_from(__name__) + _PEOPLE_MODELS_1
