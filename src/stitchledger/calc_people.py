"""People arithmetic: turnover, fatigue, guarantees, training payback.

Labour cost beyond the wage line: what a leaver really costs, how
output decays across a long shift, the floor a piece-rate system
must guarantee, and when cross-training pays for itself in cover.
"""

from __future__ import annotations

from stitchledger.engine import calcs_from, model_rows

_PEOPLE_ROWS_1 = model_rows(
    "production",
    "fatigue-factor|shift_hours base_efficiency_bp:bp fatigue_bp_per_hour:bp=150|"
    "hours:decimal:shift_hours,base:integer:base_efficiency_bp,"
    "fatigue:integer:fatigue_bp_per_hour|"
    "!2:out_of_range:shift_hours must be between 0 and 24::hours <= 0 or hours > 24;"
    "efficiencies=[max(base - fatigue * hour, 0) for hour in range(int(hours))] or [base];"
    "average=Decimal(sum(efficiencies)) / len(efficiencies)|"
    "='fatigue_material' if base - average > 500 else 'fatigue_minor'|"
    "starting_efficiency_bp=base;final_hour_efficiency_bp=efficiencies[-1];"
    "average_efficiency_bp=v.quantize(average, '1');"
    "output_loss_pct=pct(Decimal(base) - average, Decimal(base)) if base else '0.00'|"
    "Average efficiency across a shift as fatigue compounds hourly.",
    "skill-coverage-index|certified_operators:i required_operators:i "
    "advanced_operators:i=0|certified:integer:certified_operators,"
    "required:positive_int:required_operators,advanced:integer:advanced_operators|"
    "!2:bad_counts:advanced_operators cannot exceed certified_operators::"
    "advanced > certified;depth=certified + advanced;"
    "index=Decimal(depth) * 100 / required|"
    "='single_point' if certified <= 1 else 'below_bench' if index < 100 else 'covered'|"
    "weighted_depth=depth;coverage_index_pct=v.quantize(index);"
    "shortfall_operators=max(required - certified, 0)|"
    "Coverage depth index weighting advanced operators double.",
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

PEOPLE_CALCS = calcs_from(__name__) + _PEOPLE_ROWS_1
