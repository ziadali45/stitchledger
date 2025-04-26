"""Automation arithmetic: conveyors, hangers and automated cutting.

Automation is bought with capital and repaid in minutes. These
calculators state conveyor throughput, hanger-system capacity,
automated cutter output, payback periods and utilisation so
equipment cases carry arithmetic, not vendor promises.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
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


@C("sensors:i false_alarms_per_day:i minutes_per_alarm")
def sensor_alarm_workload(values: Values) -> CalcResult:
    """False-alarm workload from a sensor fleet at a stated rate.

    Sensors times false alarms times handling minutes is
    attention tax; hours stated plainly separate monitoring
    that helps from monitoring that cries wolf.
    """
    sensor_count = values.positive_int("sensors")
    alarms_each = values.positive_int("false_alarms_per_day")
    minutes_each = values.positive("minutes_per_alarm")
    total_minutes = Decimal(sensor_count * alarms_each) * minutes_each
    return "alarms_noisy" if total_minutes > 240 else "alarms_held", {
        "alarms_per_day": sensor_count * alarms_each,
        "handling_hours_per_day": v.quantize(total_minutes / 60),
        "sensors": sensor_count,
    }


@C("cameras:i defect_detection_bp:bp defects:i")
def vision_inspection_coverage(values: Values) -> CalcResult:
    """Vision-inspection defect catch estimate at detection rate.

    Defects times detection share states caught and missed;
    missed count beside cameras keeps automated inspection
    honest about the tail it does not see.
    """
    camera_count = values.positive_int("cameras")
    detection_share = values.bp_frac("defect_detection_bp")
    defect_count = values.positive_int("defects")
    caught = Decimal(defect_count) * detection_share
    return "vision_partial" if detection_share < Decimal("0.9") else "vision_held", {
        "defects_caught": ceil(caught),
        "defects_missed": defect_count - ceil(caught),
        "detection_pct": v.quantize(detection_share * 100),
        "cameras": camera_count,
    }


@C("robots:i cycle_seconds hours_per_day")
def robot_cell_output(values: Values) -> CalcResult:
    """Robot cell output per day from cycle time and run hours.

    Robots over cycle seconds times run hours is cell output;
    stated daily it compares against the manual station it
    replaces on the same clock.
    """
    robot_count = values.positive_int("robots")
    cycle_seconds = values.positive("cycle_seconds")
    run_hours = values.positive("hours_per_day")
    per_hour = Decimal(robot_count * 3600) / cycle_seconds
    return "cell_slow" if per_hour < 100 else "cell_held", {
        "units_per_hour": v.quantize(per_hour),
        "units_per_day": v.quantize(per_hour * run_hours),
        "robots": robot_count,
    }


@C("software_cost:m users:i months:i")
def software_cost_per_user(values: Values) -> CalcResult:
    """Software cost per user per month over a licence term.

    Licence cost over users and months states seat economics;
    total beside it stops per-seat pricing hiding the annual
    commitment in the budget.
    """
    cost_cents = values.positive_int("software_cost")
    user_count = values.positive_int("users")
    month_count = values.positive_int("months")
    per_user_month = ceil(Decimal(cost_cents) / (user_count * month_count))
    return "software_dear" if per_user_month > 5000 else "software_standard", {
        "cents_per_user_month": per_user_month,
        "total_cost_cents": cost_cents,
        "users": user_count,
    }


@C("downtime_hours rate_per_hour:m")
def downtime_cost_estimate(values: Values) -> CalcResult:
    """Downtime cost from lost hours at a stated hourly rate.

    Hours times contribution rate is stoppage cost; stated
    beside hours it prices maintenance windows against the
    breakdowns they prevent.
    """
    downtime = values.positive("downtime_hours")
    rate_cents = values.positive_int("rate_per_hour")
    cost_cents = ceil(downtime * rate_cents)
    return "downtime_dear" if cost_cents > 100000 else "downtime_standard", {
        "cost_cents": cost_cents,
        "downtime_hours": v.quantize(downtime),
        "rate_cents_per_hour": rate_cents,
    }


@C("training_hours workers:i productivity_gain_bp:bp")
def training_payback_estimate(values: Values) -> CalcResult:
    """Training hours per worker against stated productivity gain.

    Training hours over workers states investment per head;
    gain share beside it frames payback discussion with the
    assumption named, not buried.
    """
    training = values.positive("training_hours")
    worker_count = values.positive_int("workers")
    gain_share = values.bp_frac("productivity_gain_bp")
    return "training_heavy" if training / worker_count > 40 else "training_standard", {
        "hours_per_worker": v.quantize(training / worker_count),
        "productivity_gain_pct": v.quantize(gain_share * 100),
        "workers": worker_count,
    }


AUTOMATION_MODEL_CALCS: tuple[Calc, ...] = C.calcs
