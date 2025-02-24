"""Exact outcomes for maintenance and energy calculators.

Pins derive from the stated bases: availability on loading time,
leak volume over pressurised hours, sensible heat at 4.186 kJ/kg/C
converted at 3600 kJ per kWh, lumen method with utilisation and
maintenance factors, and usable tank volume before autonomy.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals

MAINTENANCE_CASES = [
    (
        "preventive-maintenance-compliance",
        {"scheduled": "120", "completed": "114", "overdue": "0"},
        {"completion_rate_pct": "95.00", "open_jobs": 6, "verdict": "compliant"},
    ),
    (
        "preventive-maintenance-compliance",
        {"scheduled": "120", "completed": "110", "overdue": "4"},
        {"completion_rate_pct": "91.67", "overdue_jobs": 4, "verdict": "overdue_present"},
    ),
    (
        "breakdown-response-time",
        {"breakdowns": "20", "total_response_minutes": "500", "total_repair_minutes": "1800"},
        {
            "mean_response_minutes": "25.00",
            "mean_repair_minutes": "90.00",
            "mean_total_downtime_minutes": "115.00",
            "response_share_pct": "21.74",
            "verdict": "response_within_target",
        },
    ),
    (
        "breakdown-response-time",
        {"breakdowns": "20", "total_response_minutes": "900", "total_repair_minutes": "1800"},
        {"mean_response_minutes": "45.00", "verdict": "response_slow"},
    ),
    (
        "machine-availability",
        {
            "planned_minutes": "10080",
            "unplanned_stop_minutes": "720",
            "planned_stop_minutes": "480",
        },
        {
            "loading_minutes": 9600,
            "operating_minutes": 8880,
            "availability_pct": "92.50",
            "unplanned_loss_pct": "7.50",
            "verdict": "high_availability",
        },
    ),
    (
        "compressed-air-leak-cost",
        {
            "leak_litres_per_second": "5",
            "hours_per_day": "16",
            "days_per_year": "300",
            "cost_cents_per_m3": "2",
        },
        {
            "annual_volume_m3": "86400.0",
            "daily_volume_m3": "288.0",
            "annual_cost_cents": 172800,
            "monthly_cost_cents": 14400,
            "verdict": "material_leak",
        },
    ),
    (
        "sewing-machine-energy",
        {
            "machines": "100",
            "motor_kw": "0.4",
            "hours_per_day": "10",
            "days": "26",
            "tariff_cents_per_kwh": "12",
        },
        {
            "total_kwh": "6240.0",
            "kwh_per_machine_day": "2.400",
            "connected_kw": "40.0",
            "average_draw_kw": "24.0",
            "energy_cost_cents": 74880,
            "verdict": "energy_costed",
        },
    ),
    (
        "boiler-blowdown-loss",
        {
            "steam_kg_per_hour": "2000",
            "blowdown_bp": "500",
            "operating_hours": "4000",
            "energy_cost_cents_per_kwh": "10",
        },
        {
            "blowdown_kg": "400000.0",
            "heat_loss_kwh": "34883.3",
            "heat_loss_cost_cents": 348834,
            "blowdown_pct": "5.00",
            "verdict": "blowdown_controlled",
        },
    ),
    (
        "condensate-return-saving",
        {
            "steam_kg_per_hour": "2000",
            "return_bp": "7000",
            "operating_hours": "4000",
            "energy_cost_cents_per_kwh": "10",
        },
        {
            "returned_kg": "5600000.0",
            "makeup_kg": "2400000.0",
            "heat_saved_kwh": "358135.6",
            "saving_cents": 3581356,
            "verdict": "return_strong",
        },
    ),
    (
        "lighting-lux-adequacy",
        {"fixtures": "400", "lumens_per_fixture": "4000", "area_m2": "1000"},
        {
            "maintained_lux": "896.0",
            "fixtures_needed": 335,
            "extra_fixtures": 0,
            "verdict": "lux_adequate",
        },
    ),
    (
        "lighting-lux-adequacy",
        {"fixtures": "200", "lumens_per_fixture": "4000", "area_m2": "1000"},
        {"maintained_lux": "448.0", "extra_fixtures": 135, "verdict": "lux_shortfall"},
    ),
    (
        "ventilation-air-changes",
        {"room_volume_m3": "6000", "fan_airflow_m3_per_hour": "9000", "fans": "4"},
        {
            "air_changes_per_hour": "6.00",
            "total_airflow_m3_per_hour": "36000.0",
            "fans_needed": 4,
            "verdict": "ventilation_adequate",
        },
    ),
    (
        "ventilation-air-changes",
        {"room_volume_m3": "6000", "fan_airflow_m3_per_hour": "9000", "fans": "2"},
        {"air_changes_per_hour": "3.00", "extra_fans": 2, "verdict": "ventilation_shortfall"},
    ),
    (
        "dust-extraction-airflow",
        {"hoods": "10", "face_velocity_m_s": "0.5", "hood_area_m2": "0.4"},
        {
            "airflow_m3_per_second": "2.000",
            "airflow_m3_per_hour": "7200.0",
            "duct_area_m2": "0.111",
            "duct_diameter_mm": "376.1",
            "verdict": "extraction_sized",
        },
    ),
    (
        "needle-change-cost",
        {
            "machines": "100",
            "change_interval_hours": "40",
            "operating_hours": "200",
            "needle_cost_cents": "35",
            "change_minutes": "2",
        },
        {
            "replacements_per_machine": 4,
            "total_replacements": 400,
            "needle_cost_cents": 14000,
            "changeover_minutes": "800.0",
            "needles_consumed_including_initial": 500,
            "verdict": "needle_plan_costed",
        },
    ),
    (
        "generator-load-factor",
        {
            "rated_kw": "500",
            "avg_load_kw": "300",
            "peak_load_kw": "450",
            "hours": "100",
            "fuel_litres_per_kwh": "0.27",
        },
        {
            "load_factor_pct": "60.00",
            "peak_share_pct": "90.00",
            "headroom_kw": "50.0",
            "fuel_litres": "8100.0",
            "verdict": "load_healthy",
        },
    ),
    (
        "generator-load-factor",
        {
            "rated_kw": "500",
            "avg_load_kw": "100",
            "peak_load_kw": "180",
            "hours": "100",
            "fuel_litres_per_kwh": "0.27",
        },
        {"load_factor_pct": "20.00", "verdict": "underloaded"},
    ),
    (
        "generator-load-factor",
        {
            "rated_kw": "500",
            "avg_load_kw": "400",
            "peak_load_kw": "550",
            "hours": "100",
            "fuel_litres_per_kwh": "0.27",
        },
        {"peak_share_pct": "110.00", "headroom_kw": "-50.0", "verdict": "overloaded"},
    ),
    (
        "diesel-storage-autonomy",
        {"tank_litres": "5000", "consumption_litres_per_hour": "80"},
        {
            "usable_litres": "4500.0",
            "autonomy_hours": "56.2",
            "shortfall_litres": "1260.0",
            "tank_litres_needed": "6400.0",
            "verdict": "autonomy_shortfall",
        },
    ),
    (
        "diesel-storage-autonomy",
        {"tank_litres": "10000", "consumption_litres_per_hour": "80"},
        {"autonomy_hours": "112.5", "autonomy_days": "4.69", "verdict": "autonomy_met"},
    ),
    (
        "lubrication-compliance",
        {
            "points": "400",
            "serviced_on_time": "390",
            "overdue": "0",
            "lubricant_ml_per_point": "15",
            "cost_cents_per_litre": "800",
        },
        {
            "coverage_pct": "97.50",
            "lubricant_litres_per_round": "6.000",
            "cost_cents_per_round": 4800,
            "verdict": "lubrication_compliant",
        },
    ),
    (
        "lubrication-compliance",
        {
            "points": "400",
            "serviced_on_time": "350",
            "overdue": "20",
            "lubricant_ml_per_point": "15",
            "cost_cents_per_litre": "800",
        },
        {"coverage_pct": "87.50", "overdue_points": 20, "verdict": "lubrication_overdue"},
    ),
]


@calc_cases(MAINTENANCE_CASES, group="planning")
def test_maintenance_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


MAINTENANCE_REFUSALS = [
    ("preventive-maintenance-compliance", {"scheduled": "10", "completed": "11", "overdue": "0"}),
    (
        "machine-availability",
        {"planned_minutes": "1000", "unplanned_stop_minutes": "900", "planned_stop_minutes": "200"},
    ),
    (
        "condensate-return-saving",
        {
            "steam_kg_per_hour": "2000",
            "return_bp": "7000",
            "operating_hours": "100",
            "feedwater_temp_c": "80",
            "condensate_temp_c": "80",
            "energy_cost_cents_per_kwh": "10",
        },
    ),
    (
        "generator-load-factor",
        {
            "rated_kw": "500",
            "avg_load_kw": "300",
            "peak_load_kw": "250",
            "hours": "10",
            "fuel_litres_per_kwh": "0.27",
        },
    ),
    (
        "lubrication-compliance",
        {
            "points": "100",
            "serviced_on_time": "90",
            "overdue": "11",
            "lubricant_ml_per_point": "15",
            "cost_cents_per_litre": "800",
        },
    ),
]


@calc_refusals(MAINTENANCE_REFUSALS)
def test_maintenance_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""
