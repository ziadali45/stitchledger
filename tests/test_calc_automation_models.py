"""Automation calculator outcomes, hand-derived."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

AUTOMATION_CASES = [
    (
        "conveyor-throughput",
        {"speed_m_per_minute": "12", "spacing_m": "0.5"},
        {"units_per_hour": "1440.00", "verdict": "conveyor_held"},
    ),
    (
        "hanger-system-capacity",
        {"stations": "30", "cycle_minutes": "12", "efficiency_bp": "8000"},
        {"garments_per_hour": "120.00", "garments_per_shift": "960.00"},
    ),
    (
        "automated-cutter-output",
        {"plies": "60", "cut_minutes": "20", "layers_per_hour_target": "150"},
        {"plies_per_hour": "180.00", "verdict": "cutter_held"},
    ),
    (
        "automation-payback-period",
        {"equipment_cost": "120000.00", "monthly_saving": "5000.00"},
        {"payback_months": "24.00", "payback_years": "2.00"},
    ),
    (
        "equipment-utilisation-rate",
        {"run_hours": "120", "available_hours": "160"},
        {"utilisation_pct": "75.00", "idle_hours": "40.00"},
    ),
    (
        "automation-labour-effect",
        {
            "operators_before": "20",
            "operators_after": "15",
            "output_before": "800",
            "output_after": "900",
        },
        {"productivity_gain_pct": "50.00", "operator_change": -5},
    ),
    (
        "sensor-alarm-workload",
        {"sensors": "20", "false_alarms_per_day": "2", "minutes_per_alarm": "5"},
        {"alarms_per_day": 40, "handling_hours_per_day": "3.33"},
    ),
    (
        "vision-inspection-coverage",
        {"cameras": "4", "defect_detection_bp": "9500", "defects": "200"},
        {"defects_caught": 190, "defects_missed": 10},
    ),
    (
        "robot-cell-output",
        {"robots": "2", "cycle_seconds": "30", "hours_per_day": "16"},
        {"units_per_hour": "240.00", "units_per_day": "3840.00"},
    ),
    (
        "software-cost-per-user",
        {"software_cost": "24000.00", "users": "50", "months": "12"},
        {"cents_per_user_month": 4000, "verdict": "software_standard"},
    ),
    (
        "downtime-cost-estimate",
        {"downtime_hours": "8", "rate_per_hour": "500.00"},
        {"cost_cents": 400000, "verdict": "downtime_dear"},
    ),
    (
        "training-payback-estimate",
        {"training_hours": "800", "workers": "40", "productivity_gain_bp": "1000"},
        {"hours_per_worker": "20.00", "productivity_gain_pct": "10.00"},
    ),
]

AUTOMATION_REFUSALS = [
    ("equipment-utilisation-rate", {"run_hours": "200", "available_hours": "160"}),
    ("conveyor-throughput", {"speed_m_per_minute": "0", "spacing_m": "0.5"}),
]


@calc_cases(AUTOMATION_CASES, "production")
def test_automation_cases() -> None:
    pass


@calc_refusals(AUTOMATION_REFUSALS)
def test_automation_refusals() -> None:
    pass
