"""Reliability arithmetic: OEE, downtime cost, spares, replacement.

Overall equipment effectiveness as availability times performance
times quality, the piece value a stopped bottleneck burns per hour,
and the spares and backlog levels that keep repair waiting on parts
from becoming the real downtime.
"""

from __future__ import annotations

from stitchledger.engine import calcs_from, model_rows

_RELIABILITY_ROWS_1 = model_rows(
    "production",
    "oee-score|planned_minutes:i downtime_minutes:i ideal_pieces:i actual_pieces:i "
    "good_pieces:i|planned:positive_int:planned_minutes,downtime:integer:downtime_minutes,"
    "ideal:positive_int:ideal_pieces,actual:integer:actual_pieces,good:integer:good_pieces|"
    "!2:bad_downtime:downtime_minutes cannot exceed planned_minutes::downtime > planned;"
    "!2:bad_counts:good_pieces cannot exceed actual_pieces::good > actual;"
    "availability=Decimal(planned - downtime) / planned;"
    "performance=Decimal(actual) / ideal;"
    "quality=Decimal(good) / actual if actual else Decimal(0);"
    "oee=availability * performance * quality|"
    "='world_class' if oee >= Decimal('0.85') else 'improvement_headroom'|"
    "availability_pct=v.quantize(availability * 100);"
    "performance_pct=v.quantize(performance * 100);quality_pct=v.quantize(quality * 100);"
    "oee_pct=v.quantize(oee * 100);"
    "binding_loss='availability' if availability <= performance and "
    "availability <= quality else 'performance' if performance <= quality else 'quality'|"
    "Overall equipment effectiveness: availability x performance x quality.",
    "criticality-score|breakdowns_per_year:i downtime_hours_per_breakdown "
    "line_stop_bp:bp=10000|breakdowns:integer:breakdowns_per_year,"
    "hours_each:positive:downtime_hours_per_breakdown,stop_share:bp_frac:line_stop_bp|"
    "gross=Decimal(breakdowns) * hours_each;expected=gross * stop_share;"
    "band='critical' if expected >= 100 else 'major' if expected >= 40 else 'minor'|"
    "=band|gross_downtime_hours=v.quantize(gross);"
    "expected_line_stop_hours=v.quantize(expected);band=band|"
    "Expected annual line-stop hours from a machine's failure pattern.",
    "downtime-cost|downtime_hours bottleneck_pieces_per_hour:i contribution_cents_per_piece:i "
    "repair_cost_cents:i=0|downtime_cost_hours:positive:downtime_hours,"
    "downtime_cost_rate:positive_int:bottleneck_pieces_per_hour,"
    "contribution:integer:contribution_cents_per_piece,repair:integer:repair_cost_cents|"
    "lost_pieces=downtime_cost_hours * downtime_cost_rate;lost_contribution=lost_pieces * "
    "contribution|contribution_dominates repair_dominates lost_contribution > repair|"
    "lost_pieces=v.quantize(lost_pieces, '1');"
    "lost_contribution_cents=v.quantize(lost_contribution, '1');repair_cost_cents=repair;"
    "total_downtime_cost_cents=v.quantize(lost_contribution + repair, '1');"
    "cost_per_hour_cents=v.quantize((lost_contribution + repair) / downtime_cost_hours, '1')|"
    "Lost contribution from bottleneck downtime plus the repair bill..",
    "spare-parts-stock|usage_per_month lead_time_months safety_stock:i=0 unit_cost_cents:i=0|"
    "usage:positive:usage_per_month,lead:positive:lead_time_months,safety:integer:safety_stock,"
    "unit_cost:integer:unit_cost_cents|reorder=usage * lead + safety;max_stock=reorder + usage|"
    "lean_bin buffered_bin safety == 0|reorder_point_units=ceil(reorder);"
    "max_stock_units=ceil(max_stock);stock_value_cents=ceil(max_stock) * unit_cost;"
    "months_of_cover_at_max=v.quantize(max_stock / usage)|Reorder point and stock value for a "
    "spare part.~Reorder when stock covers lead-time usage plus safety stock, the capital tied "
    "in the bin is stated so slow spares are chosen deliberately, not accumulated.",
    "maintenance-backlog-weeks|backlog_hours crew_hours_per_week:i=40 target_weeks:i=2|"
    "backlog:decimal:backlog_hours,crew:positive_int:crew_hours_per_week,"
    "target:positive_int:target_weeks|weeks=backlog / crew;required_crew=backlog / target|"
    "backlog_exceeds_target backlog_controlled weeks > target|backlog_weeks=v.quantize(weeks);"
    "required_crew_hours_per_week=v.quantize(required_crew);"
    "extra_crew_hours_per_week=v.quantize(max(required_crew - crew, Decimal(0)))|Weeks of crew "
    "time the open backlog represents against target..",
    "replacement-payback|new_machine_cost_cents:i annual_downtime_hours "
    "downtime_cost_cents_per_hour:i annual_repair_cents:i=0|"
    "cost:positive_int:new_machine_cost_cents,"
    "replacement_payback_hours:decimal:annual_downtime_hours,"
    "hourly:integer:downtime_cost_cents_per_hour,repair:integer:annual_repair_cents|"
    "annual_saving=replacement_payback_hours * hourly + repair;!2:no_saving:annual saving must "
    "be positive to price payback:annual_saving <= 0;payback=Decimal(cost) / annual_saving|"
    "replace keep_repairing payback <= 3|annual_saving_cents=v.quantize(annual_saving, '1');"
    "payback_years=v.quantize(payback);five_year_net_cents=v.quantize(annual_saving * 5 - cost,"
    " '1')|New machine cost against downtime and repair savings per year..",
)

RELIABILITY_CALCS = calcs_from(__name__) + _RELIABILITY_ROWS_1
