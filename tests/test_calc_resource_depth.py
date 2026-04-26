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
)


@calc_cases(CASES, group="production")
def test_resource_depth_cases() -> None:
    pass


@calc_refusals(REFUSALS)
def test_resource_depth_refusals() -> None:
    pass
