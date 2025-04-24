"""Automation arithmetic: conveyors, hangers and automated cutting.

Automation is bought with capital and repaid in minutes. These
calculators state conveyor throughput, hanger-system capacity,
automated cutter output, payback periods and utilisation so
equipment cases carry arithmetic, not vendor promises.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped
from stitchledger.errors import out_of_range

C = grouped("production")


@C("speed_m_per_minute spacing_m")
def conveyor_throughput(values: Values) -> CalcResult:
    """Conveyor units per hour from belt speed and unit spacing.

    Speed over spacing is units passing a point; per hour it
    states whether the conveyor feeds packing or starves it,
    before layout money is spent.
    """
    speed = values.positive("speed_m_per_minute")
    spacing = values.positive("spacing_m")
    per_hour = speed * 60 / spacing
    return "conveyor_slow" if per_hour < 300 else "conveyor_held", {
        "units_per_hour": v.quantize(per_hour),
        "units_per_minute": v.quantize(speed / spacing),
        "spacing_m": v.quantize(spacing),
    }


@C("stations:i cycle_minutes efficiency_bp:bp")
def hanger_system_capacity(values: Values) -> CalcResult:
    """Hanger-system garments per hour from stations and cycle time.

    Stations over cycle minutes at stated efficiency is unit
    production output; against line target it states whether
    the system or the operators set the pace.
    """
    station_count = values.positive_int("stations")
    cycle_minutes = values.positive("cycle_minutes")
    efficiency = values.bp_frac("efficiency_bp")
    per_hour = Decimal(station_count * 60) * efficiency / cycle_minutes
    return "hanger_slow" if per_hour < 100 else "hanger_held", {
        "garments_per_hour": v.quantize(per_hour),
        "garments_per_shift": v.quantize(per_hour * 8),
        "stations": station_count,
    }


@C("plies:i cut_minutes layers_per_hour_target:i")
def automated_cutter_output(values: Values) -> CalcResult:
    """Automated cutter plies per hour against a stated target.

    Plies over cut minutes is cutting output; against target
    it states whether one cutter feeds sewing or a second
    shift of cutting is the cheaper capacity.
    """
    ply_count = values.positive_int("plies")
    cut_minutes = values.positive("cut_minutes")
    target_rate = values.positive_int("layers_per_hour_target")
    per_hour = Decimal(ply_count * 60) / cut_minutes
    return "cutter_slow" if per_hour < target_rate else "cutter_held", {
        "plies_per_hour": v.quantize(per_hour),
        "minutes_per_ply": v.quantize(cut_minutes / ply_count, "0.0001"),
        "target_per_hour": target_rate,
    }


@C("equipment_cost:m monthly_saving:m")
def automation_payback_period(values: Values) -> CalcResult:
    """Automation payback months from equipment cost and saving.

    Cost over monthly saving is payback; stated in months and
    years it separates investment from fashion in the capital
    budget, with saving assumptions named by the caller.
    """
    cost_cents = values.positive_int("equipment_cost")
    saving_cents = values.positive_int("monthly_saving")
    months = Decimal(cost_cents) / saving_cents
    return "payback_long" if months > 36 else "payback_held", {
        "payback_months": v.quantize(months),
        "payback_years": v.quantize(months / 12),
        "annual_saving_cents": saving_cents * 12,
    }


@C("run_hours available_hours")
def equipment_utilisation_rate(values: Values) -> CalcResult:
    """Equipment utilisation share of available hours actually run.

    Run over available hours states whether capital sweats or
    idles; below half, the next machine is a scheduling
    problem wearing a purchase order.
    """
    run_hours = values.positive("run_hours")
    available_hours = values.positive("available_hours")
    if run_hours > available_hours:
        raise out_of_range("run_hours cannot exceed available_hours", field="run_hours")
    share = run_hours / available_hours
    return "utilisation_low" if share < Decimal("0.5") else "utilisation_held", {
        "utilisation_pct": v.quantize(share * 100),
        "idle_hours": v.quantize(available_hours - run_hours),
        "run_hours": v.quantize(run_hours),
    }


@C("operators_before:i operators_after:i output_before:i output_after:i")
def automation_labour_effect(values: Values) -> CalcResult:
    """Labour productivity change after an automation step.

    Output per operator before and after states the real
    effect; headcount change beside it keeps productivity
    claims honest about where the gain came from.
    """
    before_ops = values.positive_int("operators_before")
    after_ops = values.positive_int("operators_after")
    before_output = values.positive_int("output_before")
    after_output = values.positive_int("output_after")
    before_rate = Decimal(before_output) / before_ops
    after_rate = Decimal(after_output) / after_ops
    gain_share = (after_rate - before_rate) / before_rate
    return "productivity_up" if gain_share > 0 else "productivity_flat", {
        "output_per_operator_before": v.quantize(before_rate),
        "output_per_operator_after": v.quantize(after_rate),
        "productivity_gain_pct": v.quantize(gain_share * 100),
        "operator_change": after_ops - before_ops,
    }


AUTOMATION_MODEL_CALCS: tuple[Calc, ...] = C.calcs
