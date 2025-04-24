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
