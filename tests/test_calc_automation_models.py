"""Automation calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

AUTOMATION_CASES = calc_rows(
    "conveyor-throughput|speed_m_per_minute,spacing_m",
    "12;0.5|units_per_hour=1440.00;verdict=conveyor_held",
    "hanger-system-capacity|stations,cycle_minutes,efficiency_bp",
    "30;12;8000|garments_per_hour=120.00;garments_per_shift=960.00",
    "automated-cutter-output|plies,cut_minutes,layers_per_hour_target",
    "60;20;150|plies_per_hour=180.00;verdict=cutter_held",
    "automation-payback-period|equipment_cost,monthly_saving",
    "120000.00;5000.00|payback_months=24.00;payback_years=2.00",
    "equipment-utilisation-rate|run_hours,available_hours",
    "120;160|utilisation_pct=75.00;idle_hours=40.00",
    "automation-labour-effect|operators_before,operators_after,output_before,output_after",
    "20;15;800;900|productivity_gain_pct=50.00;operator_change=-5",
    "sensor-alarm-workload|sensors,false_alarms_per_day,minutes_per_alarm",
    "20;2;5|alarms_per_day=40;handling_hours_per_day=3.33",
    "vision-inspection-coverage|cameras,defect_detection_bp,defects",
    "4;9500;200|defects_caught=190;defects_missed=10",
    "robot-cell-output|robots,cycle_seconds,hours_per_day",
    "2;30;16|units_per_hour=240.00;units_per_day=3840.00",
    "software-cost-per-user|software_cost,users,months",
    "24000.00;50;12|cents_per_user_month=4000;verdict=software_standard",
    "downtime-cost-estimate|downtime_hours,rate_per_hour",
    "8;500.00|cost_cents=400000;verdict=downtime_dear",
    "training-payback-estimate|training_hours,workers,productivity_gain_bp",
    "800;40;1000|hours_per_worker=20.00;productivity_gain_pct=10.00",
)

AUTOMATION_REFUSALS = refusal_rows(
    "equipment-utilisation-rate|run_hours=200;available_hours=160",
    "conveyor-throughput|speed_m_per_minute=0;spacing_m=0.5",
)


@calc_cases(AUTOMATION_CASES, "production")
def test_automation_cases() -> None:
    pass


@calc_refusals(AUTOMATION_REFUSALS)
def test_automation_refusals() -> None:
    pass
