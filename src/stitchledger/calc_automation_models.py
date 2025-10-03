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


C.models(
    "conveyor-throughput|speed_m_per_minute spacing_m|speed:positive:speed_m_per_minute,"
    "spacing:positive:spacing_m|per_hour=speed * 60 / spacing|conveyor_slow conveyor_held "
    "per_hour < 300|units_per_hour=v.quantize(per_hour);units_per_minute=v.quantize(speed / "
    "spacing);spacing_m=v.quantize(spacing)|Conveyor units per hour from belt speed and unit "
    "spacing.~Speed over spacing is units passing a point, per hour it states whether the "
    "conveyor feeds packing or starves it, before layout money is spent.",
    "hanger-system-capacity|stations:i cycle_minutes efficiency_bp:bp|"
    "station_count:positive_int:stations,cycle_minutes:positive:cycle_minutes,"
    "efficiency:bp_frac:efficiency_bp|per_hour=Decimal(station_count * 60) * efficiency / "
    "cycle_minutes|hanger_slow hanger_held per_hour < 100|"
    "garments_per_hour=v.quantize(per_hour);garments_per_shift=v.quantize(per_hour * 8);"
    "stations=station_count|Hanger-system garments per hour from stations and cycle "
    "time.~Stations over cycle minutes at stated efficiency is unit production output, against "
    "line target it states whether the system or the operators set the pace.",
    "automated-cutter-output|plies:i cut_minutes layers_per_hour_target:i|"
    "ply_count:positive_int:plies,cut_minutes:positive:cut_minutes,"
    "target_rate:positive_int:layers_per_hour_target|per_hour=Decimal(ply_count * 60) / "
    "cut_minutes|cutter_slow cutter_held per_hour < target_rate|"
    "plies_per_hour=v.quantize(per_hour);minutes_per_ply=v.quantize(cut_minutes / ply_count, "
    "'0.0001');target_per_hour=target_rate|Automated cutter plies per hour against a stated "
    "target.~Plies over cut minutes is cutting output, against target it states whether one "
    "cutter feeds sewing or a second shift of cutting is the cheaper capacity.",
    "automation-payback-period|equipment_cost:m monthly_saving:m|"
    "cost_cents:positive_int:equipment_cost,saving_cents:positive_int:monthly_saving|"
    "months=Decimal(cost_cents) / saving_cents|payback_long payback_held months > 36|"
    "payback_months=v.quantize(months);payback_years=v.quantize(months / 12);"
    "annual_saving_cents=saving_cents * 12|Automation payback months from equipment cost and "
    "saving.~Cost over monthly saving is payback, stated in months and years it separates "
    "investment from fashion in the capital budget, with saving assumptions named by the "
    "caller.",
    "automation-labour-effect|operators_before:i operators_after:i output_before:i "
    "output_after:i|before_ops:positive_int:operators_before,"
    "after_ops:positive_int:operators_after,before_output:positive_int:output_before,"
    "after_output:positive_int:output_after|before_rate=Decimal(before_output) / before_ops;"
    "after_rate=Decimal(after_output) / after_ops;gain_share=(after_rate - before_rate) / "
    "before_rate|productivity_up productivity_flat gain_share > 0|"
    "output_per_operator_before=v.quantize(before_rate);"
    "output_per_operator_after=v.quantize(after_rate);"
    "productivity_gain_pct=v.quantize(gain_share * 100);operator_change=after_ops - before_ops|"
    "Labour productivity change after an automation step.~Output per operator before and after "
    "states the real effect, headcount change beside it keeps productivity claims honest about "
    "where the gain came from.",
    "sensor-alarm-workload|sensors:i false_alarms_per_day:i minutes_per_alarm|"
    "sensor_count:positive_int:sensors,alarms_each:positive_int:false_alarms_per_day,"
    "minutes_each:positive:minutes_per_alarm|total_minutes=Decimal(sensor_count * alarms_each) "
    "* minutes_each|alarms_noisy alarms_held total_minutes > 240|alarms_per_day=sensor_count * "
    "alarms_each;handling_hours_per_day=v.quantize(total_minutes / 60);sensors=sensor_count|"
    "False-alarm workload from a sensor fleet at a stated rate.~Sensors times false alarms "
    "times handling minutes is attention tax, hours stated plainly separate monitoring that "
    "helps from monitoring that cries wolf.",
    "vision-inspection-coverage|cameras:i defect_detection_bp:bp defects:i|"
    "camera_count:positive_int:cameras,detection_share:bp_frac:defect_detection_bp,"
    "defect_count:positive_int:defects|caught=Decimal(defect_count) * detection_share|"
    "vision_partial vision_held detection_share < Decimal('0.9')|defects_caught=ceil(caught);"
    "defects_missed=defect_count - ceil(caught);detection_pct=v.quantize(detection_share * "
    "100);cameras=camera_count|Vision-inspection defect catch estimate at detection "
    "rate.~Defects times detection share states caught and missed, missed count beside cameras "
    "keeps automated inspection honest about the tail it does not see.",
    "robot-cell-output|robots:i cycle_seconds hours_per_day|robot_count:positive_int:robots,"
    "cycle_seconds:positive:cycle_seconds,run_hours:positive:hours_per_day|"
    "per_hour=Decimal(robot_count * 3600) / cycle_seconds|cell_slow cell_held per_hour < 100|"
    "units_per_hour=v.quantize(per_hour);units_per_day=v.quantize(per_hour * run_hours);"
    "robots=robot_count|Robot cell output per day from cycle time and run hours.~Robots over "
    "cycle seconds times run hours is cell output, stated daily it compares against the manual "
    "station it replaces on the same clock.",
    "software-cost-per-user|software_cost:m users:i months:i|"
    "cost_cents:positive_int:software_cost,user_count:positive_int:users,"
    "month_count:positive_int:months|per_user_month=ceil(Decimal(cost_cents) / (user_count * "
    "month_count))|software_dear software_standard per_user_month > 5000|"
    "cents_per_user_month=per_user_month;total_cost_cents=cost_cents;users=user_count|Software "
    "cost per user per month over a licence term.~Licence cost over users and months states "
    "seat economics, total beside it stops per-seat pricing hiding the annual commitment in "
    "the budget.",
    "downtime-cost-estimate|downtime_hours rate_per_hour:m|downtime:positive:downtime_hours,"
    "rate_cents:positive_int:rate_per_hour|cost_cents=ceil(downtime * rate_cents)|"
    "downtime_dear downtime_standard cost_cents > 100000|cost_cents=cost_cents;"
    "downtime_hours=v.quantize(downtime);rate_cents_per_hour=rate_cents|Downtime cost from "
    "lost hours at a stated hourly rate.~Hours times contribution rate is stoppage cost, "
    "stated beside hours it prices maintenance windows against the breakdowns they prevent.",
    "training-payback-estimate|training_hours workers:i productivity_gain_bp:bp|"
    "training:positive:training_hours,worker_count:positive_int:workers,"
    "gain_share:bp_frac:productivity_gain_bp|-|training_heavy training_standard training / "
    "worker_count > 40|hours_per_worker=v.quantize(training / worker_count);"
    "productivity_gain_pct=v.quantize(gain_share * 100);workers=worker_count|Training hours "
    "per worker against stated productivity gain.~Training hours over workers states "
    "investment per head, gain share beside it frames payback discussion with the assumption "
    "named, not buried.",
)

AUTOMATION_MODEL_CALCS: tuple[Calc, ...] = C.calcs
