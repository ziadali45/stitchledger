"""Exact outcomes for maintenance and energy calculators.

Pins derive from the stated bases: availability on loading time,
leak volume over pressurised hours, sensible heat at 4.186 kJ/kg/C
converted at 3600 kJ per kWh, lumen method with utilisation and
maintenance factors, and usable tank volume before autonomy.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

MAINTENANCE_CASES = (
    calc_table(
        "preventive-maintenance-compliance",
        ("scheduled", "completed", "overdue"),
        [
            (
                ("120", "114", "0"),
                {"completion_rate_pct": "95.00", "open_jobs": 6, "verdict": "compliant"},
            ),
            (
                ("120", "110", "4"),
                {"completion_rate_pct": "91.67", "overdue_jobs": 4, "verdict": "overdue_present"},
            ),
        ],
    )
    + calc_table(
        "breakdown-response-time",
        ("breakdowns", "total_response_minutes", "total_repair_minutes"),
        [
            (
                ("20", "500", "1800"),
                {
                    "mean_response_minutes": "25.00",
                    "mean_repair_minutes": "90.00",
                    "mean_total_downtime_minutes": "115.00",
                    "response_share_pct": "21.74",
                    "verdict": "response_within_target",
                },
            ),
            (("20", "900", "1800"), {"mean_response_minutes": "45.00", "verdict": "response_slow"}),
        ],
    )
    + calc_table(
        "machine-availability",
        ("planned_minutes", "unplanned_stop_minutes", "planned_stop_minutes"),
        [
            (
                ("10080", "720", "480"),
                {
                    "loading_minutes": 9600,
                    "operating_minutes": 8880,
                    "availability_pct": "92.50",
                    "unplanned_loss_pct": "7.50",
                    "verdict": "high_availability",
                },
            )
        ],
    )
    + calc_table(
        "compressed-air-leak-cost",
        ("leak_litres_per_second", "hours_per_day", "days_per_year", "cost_cents_per_m3"),
        [
            (
                ("5", "16", "300", "2"),
                {
                    "annual_volume_m3": "86400.0",
                    "daily_volume_m3": "288.0",
                    "annual_cost_cents": 172800,
                    "monthly_cost_cents": 14400,
                    "verdict": "material_leak",
                },
            )
        ],
    )
    + calc_table(
        "sewing-machine-energy",
        ("machines", "motor_kw", "hours_per_day", "days", "tariff_cents_per_kwh"),
        [
            (
                ("100", "0.4", "10", "26", "12"),
                {
                    "total_kwh": "6240.0",
                    "kwh_per_machine_day": "2.400",
                    "connected_kw": "40.0",
                    "average_draw_kw": "24.0",
                    "energy_cost_cents": 74880,
                    "verdict": "energy_costed",
                },
            )
        ],
    )
    + calc_table(
        "boiler-blowdown-loss",
        ("steam_kg_per_hour", "blowdown_bp", "operating_hours", "energy_cost_cents_per_kwh"),
        [
            (
                ("2000", "500", "4000", "10"),
                {
                    "blowdown_kg": "400000.0",
                    "heat_loss_kwh": "34883.3",
                    "heat_loss_cost_cents": 348834,
                    "blowdown_pct": "5.00",
                    "verdict": "blowdown_controlled",
                },
            )
        ],
    )
    + calc_table(
        "condensate-return-saving",
        ("steam_kg_per_hour", "return_bp", "operating_hours", "energy_cost_cents_per_kwh"),
        [
            (
                ("2000", "7000", "4000", "10"),
                {
                    "returned_kg": "5600000.0",
                    "makeup_kg": "2400000.0",
                    "heat_saved_kwh": "358135.6",
                    "saving_cents": 3581356,
                    "verdict": "return_strong",
                },
            )
        ],
    )
    + calc_table(
        "lighting-lux-adequacy",
        ("fixtures", "lumens_per_fixture", "area_m2"),
        [
            (
                ("400", "4000", "1000"),
                {
                    "maintained_lux": "896.0",
                    "fixtures_needed": 335,
                    "extra_fixtures": 0,
                    "verdict": "lux_adequate",
                },
            ),
            (
                ("200", "4000", "1000"),
                {"maintained_lux": "448.0", "extra_fixtures": 135, "verdict": "lux_shortfall"},
            ),
        ],
    )
    + calc_table(
        "ventilation-air-changes",
        ("room_volume_m3", "fan_airflow_m3_per_hour", "fans"),
        [
            (
                ("6000", "9000", "4"),
                {
                    "air_changes_per_hour": "6.00",
                    "total_airflow_m3_per_hour": "36000.0",
                    "fans_needed": 4,
                    "verdict": "ventilation_adequate",
                },
            ),
            (
                ("6000", "9000", "2"),
                {
                    "air_changes_per_hour": "3.00",
                    "extra_fans": 2,
                    "verdict": "ventilation_shortfall",
                },
            ),
        ],
    )
    + calc_table(
        "dust-extraction-airflow",
        ("hoods", "face_velocity_m_s", "hood_area_m2"),
        [
            (
                ("10", "0.5", "0.4"),
                {
                    "airflow_m3_per_second": "2.000",
                    "airflow_m3_per_hour": "7200.0",
                    "duct_area_m2": "0.111",
                    "duct_diameter_mm": "376.1",
                    "verdict": "extraction_sized",
                },
            )
        ],
    )
    + calc_table(
        "needle-change-cost",
        (
            "machines",
            "change_interval_hours",
            "operating_hours",
            "needle_cost_cents",
            "change_minutes",
        ),
        [
            (
                ("100", "40", "200", "35", "2"),
                {
                    "replacements_per_machine": 4,
                    "total_replacements": 400,
                    "needle_cost_cents": 14000,
                    "changeover_minutes": "800.0",
                    "needles_consumed_including_initial": 500,
                    "verdict": "needle_plan_costed",
                },
            )
        ],
    )
    + calc_table(
        "generator-load-factor",
        ("rated_kw", "avg_load_kw", "peak_load_kw", "hours", "fuel_litres_per_kwh"),
        [
            (
                ("500", "300", "450", "100", "0.27"),
                {
                    "load_factor_pct": "60.00",
                    "peak_share_pct": "90.00",
                    "headroom_kw": "50.0",
                    "fuel_litres": "8100.0",
                    "verdict": "load_healthy",
                },
            ),
            (
                ("500", "100", "180", "100", "0.27"),
                {"load_factor_pct": "20.00", "verdict": "underloaded"},
            ),
            (
                ("500", "400", "550", "100", "0.27"),
                {"peak_share_pct": "110.00", "headroom_kw": "-50.0", "verdict": "overloaded"},
            ),
        ],
    )
    + calc_table(
        "diesel-storage-autonomy",
        ("tank_litres", "consumption_litres_per_hour"),
        [
            (
                ("5000", "80"),
                {
                    "usable_litres": "4500.0",
                    "autonomy_hours": "56.2",
                    "shortfall_litres": "1260.0",
                    "tank_litres_needed": "6400.0",
                    "verdict": "autonomy_shortfall",
                },
            ),
            (
                ("10000", "80"),
                {"autonomy_hours": "112.5", "autonomy_days": "4.69", "verdict": "autonomy_met"},
            ),
        ],
    )
    + calc_table(
        "lubrication-compliance",
        ("points", "serviced_on_time", "overdue", "lubricant_ml_per_point", "cost_cents_per_litre"),
        [
            (
                ("400", "390", "0", "15", "800"),
                {
                    "coverage_pct": "97.50",
                    "lubricant_litres_per_round": "6.000",
                    "cost_cents_per_round": 4800,
                    "verdict": "lubrication_compliant",
                },
            ),
            (
                ("400", "350", "20", "15", "800"),
                {"coverage_pct": "87.50", "overdue_points": 20, "verdict": "lubrication_overdue"},
            ),
        ],
    )
)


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
