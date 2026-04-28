"""Resource depth outcomes: exact solar, water, waste and carbon."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_rows, refusal_rows

CASES = calc_rows( "solar-self-consumption|generated_kwh,exported_kwh,consumption_kwh",
    "10000;1500;40000|self_consumed_kwh=8500.00;self_consumption_pct=85.00;"
    "solar_share_of_consumption_pct=21.25;grid_import_kwh=31500.00;"
    "verdict=solar_self_used",
    "10000;5000;40000|self_consumption_pct=50.00;"
    "solar_share_of_consumption_pct=12.50;verdict=solar_export_heavy",
    "water-meter-balance|intake_m3,process_m3,domestic_m3,recycled_m3",
    "1000;700;200;140|accounted_m3=900.00;unaccounted_m3=100.00;"
    "unaccounted_pct=10.00;process_share_pct=70.00;"
    "recycled_share_of_process_pct=20.00;verdict=water_unaccounted_high",
    "1000;780;200;0|unaccounted_pct=2.00;verdict=water_balance_closed",
    "waste-segregation-quality|total_waste_kg,sorted_kg,contaminated_kg",
    "2000;1200;240|clean_recyclable_kg=960.00;contamination_pct=20.00;"
    "clean_diversion_pct=48.00;landfill_kg=1040.00;"
    "verdict=segregation_contaminated",
    "2000;1000;30|clean_recyclable_kg=970.00;contamination_pct=3.00;"
    "clean_diversion_pct=48.50;verdict=segregation_clean",
    "chemical-drum-return|drums_received,drums_returned,drums_in_use,deposit_cents",
    "120;90;18;5000|return_pct=75.00;drums_unaccounted=12;"
    "deposit_at_risk_cents=60000;verdict=drums_chase",
    "120;102;18;5000|return_pct=85.00;drums_unaccounted=0;"
    "deposit_at_risk_cents=0;verdict=drums_accounted",
    "carbon-intensity-trend|emissions_tonnes,production_units",
    "50,48,42;10000,10000,12000|periods=3;first_intensity_kg_per_unit=5.0000;"
    "last_intensity_kg_per_unit=3.5000;worst_intensity_kg_per_unit=5.0000;"
    "intensity_change_pct=-30.00;total_emissions_tonnes=140.00;"
    "verdict=intensity_falling",
    "40,45;10000,10000|intensity_change_pct=12.50;verdict=intensity_rising",
)

ENERGY_CASES = calc_rows( "peak-demand-shaving|peak_kw,target_kw,shaveable_kw",
    "800;650;60,45,30|shaving_needed_kw=150.00;shaveable_kw=135.00;"
    "achievable_peak_kw=665.00;shaving_cover_pct=90.00;"
    "verdict=peak_partly_shavable",
    "800;650;100,60|shaving_cover_pct=106.67;achievable_peak_kw=650.00;"
    "verdict=peak_shavable",
    "compressed-air-pressure-drop|header_bar,end_bar,pipe_length_m",
    "7.5;6.9;200|drop_bar=0.60;drop_per_100m_bar=0.3000;end_pressure_pct=92.00;"
    "verdict=pressure_drop_watch",
    "7.5;7.4;200|drop_per_100m_bar=0.0500;end_pressure_pct=98.67;"
    "verdict=pressure_drop_low",
    "motor-part-load-cost|rated_kw,load_bp,hours,tariff_cents_per_kwh",
    "55;7500;160;12|draw_kw=41.25;load_pct=75.00;energy_kwh=6600.00;"
    "running_cost_cents=79200;spare_kw=13.75;verdict=motor_well_loaded",
    "55;2500;160;12|draw_kw=13.75;verdict=motor_oversized",
    "effluent-treatment-cost|volume_m3,chemical_cents,energy_kwh,"
    "tariff_cents_per_kwh,sludge_kg,disposal_cents_per_kg,budget_cents",
    "1200;180000;9000;12;800;45;400000|energy_cost_cents=108000;"
    "sludge_cost_cents=36000;total_cost_cents=324000;cost_per_m3_cents=270.00;"
    "budget_use_pct=81.00;verdict=treatment_within_budget",
    "1200;180000;9000;12;800;45;300000|budget_use_pct=108.00;"
    "verdict=treatment_over_budget",
    "heat-recovery-payback|recovered_kw,hours_per_year,tariff_cents_per_kwh,"
    "capex_cents",
    "40;6000;12;7200000|annual_recovered_kwh=240000.00;"
    "annual_saving_cents=2880000;payback_months=30.00;"
    "five_year_net_cents=7200000;verdict=recovery_workable",
    "40;6000;12;2880000|payback_months=12.00;verdict=recovery_fast_payback",
)

REFUSALS = refusal_rows(
    "solar-self-consumption|generated_kwh=10000;exported_kwh=11000;"
    "consumption_kwh=40000",
    "water-meter-balance|intake_m3=1000;process_m3=900;domestic_m3=200;"
    "recycled_m3=0",
    "waste-segregation-quality|total_waste_kg=2000;sorted_kg=1200;"
    "contaminated_kg=1300",
    "chemical-drum-return|drums_received=120;drums_returned=110;drums_in_use=18;"
    "deposit_cents=5000",
    "carbon-intensity-trend|emissions_tonnes=50;production_units=10000",
    "peak-demand-shaving|peak_kw=800;target_kw=850;shaveable_kw=60,45",
    "compressed-air-pressure-drop|header_bar=7.5;end_bar=7.9;pipe_length_m=200",
    "motor-part-load-cost|rated_kw=55;load_bp=7500;hours=0;tariff_cents_per_kwh=12",
    "effluent-treatment-cost|volume_m3=0;chemical_cents=180000;energy_kwh=9000;"
    "tariff_cents_per_kwh=12;sludge_kg=800;disposal_cents_per_kg=45;"
    "budget_cents=400000",
    "heat-recovery-payback|recovered_kw=40;hours_per_year=9000;"
    "tariff_cents_per_kwh=12;capex_cents=7200000",
)


@calc_cases(CASES, group="production")
def test_resource_depth_cases() -> None:
    pass


@calc_refusals(REFUSALS)
def test_resource_depth_refusals() -> None:
    pass


@calc_cases(ENERGY_CASES, group="planning")
def test_energy_depth_cases() -> None:
    pass
