"""Reliability arithmetic: OEE, downtime cost, spares, replacement.

Overall equipment effectiveness as availability times performance
times quality, the piece value a stopped bottleneck burns per hour,
and the spares and backlog levels that keep repair waiting on parts
from becoming the real downtime.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, bp_frac, ceil, d, grouped, i, positive, positive_int
from stitchledger.errors import unusable

C = grouped("production")


@C("planned_minutes:i downtime_minutes:i ideal_pieces:i actual_pieces:i good_pieces:i")
def oee_score(values: Values) -> dict[str, object]:
    """Overall equipment effectiveness: availability x performance x quality."""
    planned = positive_int(values, "planned_minutes")
    downtime = i(values, "downtime_minutes")
    ideal = positive_int(values, "ideal_pieces")
    actual = i(values, "actual_pieces")
    good = i(values, "good_pieces")
    if downtime > planned:
        raise unusable("bad_downtime", "downtime_minutes cannot exceed planned_minutes")
    if good > actual:
        raise unusable("bad_counts", "good_pieces cannot exceed actual_pieces")
    availability = Decimal(planned - downtime) / planned
    performance = Decimal(actual) / ideal
    quality = Decimal(good) / actual if actual else Decimal(0)
    oee = availability * performance * quality
    losses = {"availability": availability, "performance": performance, "quality": quality}
    binding = min(losses, key=lambda name: losses[name])
    return {
        "availability_pct": v.quantize(availability * 100),
        "performance_pct": v.quantize(performance * 100),
        "quality_pct": v.quantize(quality * 100),
        "oee_pct": v.quantize(oee * 100),
        "binding_loss": binding,
        "verdict": "world_class" if oee >= Decimal("0.85") else "improvement_headroom",
    }


@C(
    "downtime_hours bottleneck_pieces_per_hour:i"
    " contribution_cents_per_piece:i repair_cost_cents:i=0"
)
def downtime_cost(values: Values) -> dict[str, object]:
    """Lost contribution from bottleneck downtime plus the repair bill."""
    downtime_cost_hours = positive(values, "downtime_hours")
    downtime_cost_rate = positive_int(values, "bottleneck_pieces_per_hour")
    contribution = i(values, "contribution_cents_per_piece")
    repair = i(values, "repair_cost_cents")
    lost_pieces = downtime_cost_hours * downtime_cost_rate
    lost_contribution = lost_pieces * contribution
    return {
        "lost_pieces": v.quantize(lost_pieces, "1"),
        "lost_contribution_cents": v.quantize(lost_contribution, "1"),
        "repair_cost_cents": repair,
        "total_downtime_cost_cents": v.quantize(lost_contribution + repair, "1"),
        "cost_per_hour_cents": v.quantize((lost_contribution + repair) / downtime_cost_hours, "1"),
        "verdict": "contribution_dominates" if lost_contribution > repair else "repair_dominates",
    }


@C("usage_per_month lead_time_months safety_stock:i=0 unit_cost_cents:i=0")
def spare_parts_stock(values: Values) -> dict[str, object]:
    """Reorder point and stock value for a spare part.

    Reorder when stock covers lead-time usage plus safety stock;
    the capital tied in the bin is stated so slow spares are chosen
    deliberately, not accumulated.
    """
    usage = positive(values, "usage_per_month")
    lead = positive(values, "lead_time_months")
    safety = i(values, "safety_stock")
    unit_cost = i(values, "unit_cost_cents")
    reorder = usage * lead + safety
    max_stock = reorder + usage
    return {
        "reorder_point_units": ceil(reorder),
        "max_stock_units": ceil(max_stock),
        "stock_value_cents": ceil(max_stock) * unit_cost,
        "months_of_cover_at_max": v.quantize(max_stock / usage),
        "verdict": "lean_bin" if safety == 0 else "buffered_bin",
    }


@C("backlog_hours crew_hours_per_week:i=40 target_weeks:i=2")
def maintenance_backlog_weeks(values: Values) -> dict[str, object]:
    """Weeks of crew time the open backlog represents against target."""
    backlog = d(values, "backlog_hours")
    crew = positive_int(values, "crew_hours_per_week")
    target = positive_int(values, "target_weeks")
    weeks = backlog / crew
    required_crew = backlog / target
    return {
        "backlog_weeks": v.quantize(weeks),
        "required_crew_hours_per_week": v.quantize(required_crew),
        "extra_crew_hours_per_week": v.quantize(max(required_crew - crew, Decimal(0))),
        "verdict": "backlog_exceeds_target" if weeks > target else "backlog_controlled",
    }


@C(
    "new_machine_cost_cents:i annual_downtime_hours"
    " downtime_cost_cents_per_hour:i annual_repair_cents:i=0"
)
def replacement_payback(values: Values) -> dict[str, object]:
    """New machine cost against downtime and repair savings per year."""
    cost = positive_int(values, "new_machine_cost_cents")
    replacement_payback_hours = d(values, "annual_downtime_hours")
    hourly = i(values, "downtime_cost_cents_per_hour")
    repair = i(values, "annual_repair_cents")
    annual_saving = replacement_payback_hours * hourly + repair
    if annual_saving <= 0:
        raise unusable("no_saving", "annual saving must be positive to price payback")
    payback = Decimal(cost) / annual_saving
    return {
        "annual_saving_cents": v.quantize(annual_saving, "1"),
        "payback_years": v.quantize(payback),
        "five_year_net_cents": v.quantize(annual_saving * 5 - cost, "1"),
        "verdict": "replace" if payback <= 3 else "keep_repairing",
    }


@C("breakdowns_per_year:i downtime_hours_per_breakdown line_stop_bp:bp=10000")
def criticality_score(values: Values) -> dict[str, object]:
    """Expected annual line-stop hours from a machine's failure pattern.

    A machine whose failure stops the whole line carries its full
    downtime; one with a parallel twin carries only the share that
    actually stops production.
    """
    breakdowns = i(values, "breakdowns_per_year")
    hours_each = positive(values, "downtime_hours_per_breakdown")
    stop_share = bp_frac(values, "line_stop_bp")
    gross = Decimal(breakdowns) * hours_each
    expected = gross * stop_share
    if expected >= 100:
        band = "critical"
    elif expected >= 40:
        band = "major"
    else:
        band = "minor"
    return {
        "gross_downtime_hours": v.quantize(gross),
        "expected_line_stop_hours": v.quantize(expected),
        "band": band,
        "verdict": band,
    }


RELIABILITY_CALCS: tuple[Calc, ...] = C.calcs
