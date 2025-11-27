"""Resource arithmetic: electrical load, motors, steam and standby power.

Utility bills and utility capacity are decided by peaks, part-load
efficiency and autonomy under outage, not by monthly averages. Each
calculator states the load model it uses so an engineer can replace
the assumption with metered values instead of trusting a hidden one.
"""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("planning")


C.models(
    "utility-load-profile|hourly_kw:t demand_rate_cents_per_kw:i energy_rate_cents_per_kwh|"
    "hourly_loads:decimal_list:hourly_kw,"
    "demand_rate_cents_per_kw:positive_int:demand_rate_cents_per_kw,"
    "energy_rate_cents_per_kwh:decimal:energy_rate_cents_per_kwh|!2:out_of_range:hourly_loads "
    "names at most 24 hourly averages::len(hourly_loads) > 24;peak_kw=max(hourly_loads);"
    "!2:out_of_range:hourly_loads must contain a positive load::peak_kw <= 0;"
    "energy_kwh=sum(hourly_loads, Decimal(0));average_kw=energy_kwh / len(hourly_loads);"
    "load_factor=average_kw / peak_kw;demand_charge=peak_kw * demand_rate_cents_per_kw;"
    "energy_charge=energy_kwh * energy_rate_cents_per_kwh|peak_dominated load_levelled "
    "load_factor < Decimal('0.5')|hours=len(hourly_loads);peak_kw=v.quantize(peak_kw);"
    "average_kw=v.quantize(average_kw);energy_kwh=v.quantize(energy_kwh);"
    "load_factor_pct=pct(average_kw, peak_kw);demand_charge_cents=ceil(demand_charge);"
    "energy_charge_cents=ceil(energy_charge);total_charge_cents=ceil(demand_charge + "
    "energy_charge)|Peak, load factor and bill split for an hourly demand profile.",
)


C.models(
    "motor-efficiency-upgrade|motor_kw load_bp:bp old_efficiency_bp:bp new_efficiency_bp:bp "
    "hours_per_year:i tariff_cents_per_kwh upgrade_cost_cents:i|"
    "old_efficiency:bp_frac:old_efficiency_bp,new_efficiency:bp_frac:new_efficiency_bp,"
    "motor_efficiency_hours:positive_int:hours_per_year,tariff:decimal:tariff_cents_per_kwh,"
    "motor_kw:positive:motor_kw,load_bp:bp_frac:load_bp,"
    "upgrade_cost_cents:positive_int:upgrade_cost_cents|shaft_kw=motor_kw * load_bp;"
    "!2:out_of_range:new_efficiency must exceed a positive old_efficiency::old_efficiency <= 0 "
    "or new_efficiency <= old_efficiency;upgrade_cost=Decimal(upgrade_cost_cents);"
    "old_input_kw=shaft_kw / old_efficiency;new_input_kw=shaft_kw / new_efficiency;"
    "saved_kwh=(old_input_kw - new_input_kw) * motor_efficiency_hours;annual_saving=saved_kwh "
    "* tariff;!2:out_of_range:tariff must price the saved energy::annual_saving <= 0;"
    "payback_years=upgrade_cost / annual_saving|upgrade_pays upgrade_slow payback_years <= 3|"
    "shaft_kw=v.quantize(shaft_kw, '0.0001');old_input_kw=v.quantize(old_input_kw, '0.0001');"
    "new_input_kw=v.quantize(new_input_kw, '0.0001');saved_kwh_per_year=v.quantize(saved_kwh);"
    "annual_saving_cents=ceil(annual_saving);payback_years=v.quantize(payback_years)|Payback "
    "for replacing a motor at its actual shaft load.",
)


C.models(
    "boiler-steam-balance|"
    "steam_demand_kg_h:t boiler_capacity_kg_h blowdown_bp:bp=300 reserve_bp:bp=1000|"
    "hourly_demand:decimal_list:steam_demand_kg_h,"
    "boiler_steam_capacity:positive:boiler_capacity_kg_h,blowdown:bp_frac:blowdown_bp,"
    "reserve:bp_frac:reserve_bp|"
    "!2:out_of_range:steam_demand_kg_h names at most 24 hourly averages::len(hourly_demand) > 24;"
    "peak_demand=max(hourly_demand);"
    "average_demand=sum(hourly_demand, Decimal(0)) / len(hourly_demand);"
    "gross_peak=peak_demand * (1 + blowdown);required_capacity=gross_peak * (1 + reserve)|"
    "boiler_short boiler_adequate boiler_steam_capacity < required_capacity|"
    "hours=len(hourly_demand);peak_demand_kg_h=v.quantize(peak_demand);"
    "average_demand_kg_h=v.quantize(average_demand);"
    "blowdown_at_peak_kg_h=v.quantize(peak_demand * blowdown);"
    "gross_peak_kg_h=v.quantize(gross_peak);"
    "peak_utilisation_pct=pct(gross_peak, boiler_steam_capacity);"
    "required_capacity_kg_h=v.quantize(required_capacity);"
    "headroom_kg_h=v.quantize(boiler_steam_capacity - gross_peak)|"
    "Boiler headroom at peak steam demand including blowdown loss.",
    "generator-fuel-autonomy|"
    "tank_litres load_bp:bp full_load_litres_per_hour outage_hours=24|"
    "tank:positive:tank_litres,generator_fuel_load:bp_frac:load_bp,"
    "full_load_burn:positive:full_load_litres_per_hour,outage_hours:positive:outage_hours|"
    "!2:out_of_range:load_bp must state a positive generator load::generator_fuel_load <= 0;"
    "burn_per_hour=full_load_burn * (Decimal('0.3') + Decimal('0.7') * generator_fuel_load);"
    "autonomy_hours=tank / burn_per_hour;fuel_for_outage=burn_per_hour * outage_hours|"
    "fuel_short fuel_adequate autonomy_hours < outage_hours|"
    "burn_litres_per_hour=v.quantize(burn_per_hour, '0.0001');"
    "autonomy_hours=v.quantize(autonomy_hours);"
    "fuel_for_outage_litres=v.quantize(fuel_for_outage);"
    "shortfall_litres=v.quantize(max(fuel_for_outage - tank, Decimal(0)));"
    "tank_turns_for_outage=ceil(fuel_for_outage / tank)|"
    "Generator running hours from tank size and part-load fuel use.",
)


C.models(
    "hvac-heat-load|area_m2 envelope_w_per_m2=45 occupants:i machine_kw lighting_kw=0 "
    "solar_gain_kw=0 installed_tons margin_bp:bp=1000|area:positive:area_m2,"
    "solar_kw:decimal:solar_gain_kw,installed_tons:positive:installed_tons,"
    "envelope_w_per_m2:decimal:envelope_w_per_m2,occupants:positive_int:occupants,"
    "machine_kw:decimal:machine_kw,lighting_kw:decimal:lighting_kw,margin_bp:bp_frac:margin_bp|"
    "envelope_kw=area * envelope_w_per_m2 / 1000;occupant_kw=Decimal(occupants) * "
    "Decimal('0.075');internal_kw=machine_kw + lighting_kw;sensible_kw=envelope_kw + "
    "occupant_kw + internal_kw + solar_kw;required_kw=sensible_kw * (1 + margin_bp);"
    "required_tons=required_kw / Decimal('3.517')|cooling_short cooling_adequate "
    "installed_tons < required_tons|envelope_kw=v.quantize(envelope_kw);"
    "occupant_kw=v.quantize(occupant_kw);internal_kw=v.quantize(internal_kw);"
    "sensible_load_kw=v.quantize(sensible_kw);required_kw=v.quantize(required_kw);"
    "required_tons=v.quantize(required_tons);installed_tons=v.quantize(installed_tons);"
    "headroom_tons=v.quantize(installed_tons - required_tons);"
    "indicative_airflow_cfm=ceil(required_tons * 400)|Cooling load from envelope, people, "
    "machines, lights and sun.",
)


C.models(
    "solar-rooftop-yield|capacity_kwp sun_hours_per_day derate_bp:bp self_consumption_bp:bp "
    "tariff_cents_per_kwh export_tariff_cents_per_kwh=0 install_cost_cents:i|"
    "solar_rooftop_capacity:positive:capacity_kwp,sun_hours:positive:sun_hours_per_day,"
    "derate:bp_frac:derate_bp,self_share:bp_frac:self_consumption_bp,"
    "tariff_cents_per_kwh:decimal:tariff_cents_per_kwh,"
    "export_tariff_cents_per_kwh:decimal:export_tariff_cents_per_kwh,"
    "install_cost_cents:positive_int:install_cost_cents|!2:out_of_range:sun_hours cannot "
    "exceed 24::sun_hours > 24;daily_kwh=solar_rooftop_capacity * sun_hours * (1 - derate);"
    "annual_kwh=daily_kwh * 365;annual_value=annual_kwh * (self_share * tariff_cents_per_kwh + "
    "(1 - self_share) * export_tariff_cents_per_kwh);!2:out_of_range:tariffs must price the "
    "generated energy::annual_value <= 0;install_cost=Decimal(install_cost_cents);"
    "payback_years=install_cost / annual_value|solar_pays solar_slow payback_years <= 6|"
    "daily_kwh=v.quantize(daily_kwh);annual_kwh=v.quantize(annual_kwh);"
    "self_consumed_kwh=v.quantize(annual_kwh * self_share);exported_kwh=v.quantize(annual_kwh "
    "* (1 - self_share));annual_value_cents=ceil(annual_value);"
    "payback_years=v.quantize(payback_years)|Rooftop solar yield and value split by "
    "self-consumption.",
)


C.models(
    "lighting-energy-audit|fixtures:i old_watts new_watts hours_per_day days_per_year:i "
    "tariff_cents_per_kwh fixture_cost_cents:i occupancy_saving_bp:bp=0|"
    "fixtures:positive_int:fixtures,old_watts:positive:old_watts,new_watts:positive:new_watts,"
    "lighting_energy_hours:positive:hours_per_day,"
    "lighting_energy_days:positive_int:days_per_year,"
    "occupancy_saving:bp_frac:occupancy_saving_bp,"
    "tariff_cents_per_kwh:decimal:tariff_cents_per_kwh,"
    "fixture_cost_cents:positive_int:fixture_cost_cents|!2:out_of_range:new_watts must be "
    "below old_watts for a retrofit::new_watts >= old_watts;"
    "!2:out_of_range:lighting_energy_hours cannot exceed 24::lighting_energy_hours > 24;"
    "!2:out_of_range:lighting_energy_days cannot exceed 366::lighting_energy_days > 366;"
    "old_kwh=Decimal(fixtures) * old_watts * lighting_energy_hours * lighting_energy_days / "
    "1000;new_kwh=Decimal(fixtures) * new_watts * lighting_energy_hours * (1 - "
    "occupancy_saving) * lighting_energy_days / 1000;saved_kwh=old_kwh - new_kwh;"
    "annual_saving=saved_kwh * tariff_cents_per_kwh;!2:out_of_range:tariff_cents_per_kwh must "
    "price the saved energy::annual_saving <= 0;retrofit_cost=Decimal(fixtures * "
    "fixture_cost_cents);payback_years=retrofit_cost / annual_saving|lighting_pays "
    "lighting_slow payback_years <= 3|old_kwh_per_year=v.quantize(old_kwh);"
    "new_kwh_per_year=v.quantize(new_kwh);saved_kwh_per_year=v.quantize(saved_kwh);"
    "saved_pct=pct(saved_kwh, old_kwh);annual_saving_cents=ceil(annual_saving);"
    "retrofit_cost_cents=ceil(retrofit_cost);payback_years=v.quantize(payback_years)|Lighting "
    "retrofit savings from wattage, hours and occupancy control.",
)


C.models(
    "water-pumping-energy|flow_m3_per_hour head_m pump_efficiency_bp:bp hours:i "
    "tariff_cents_per_kwh|flow:positive:flow_m3_per_hour,head:positive:head_m,"
    "efficiency:bp_frac:pump_efficiency_bp,water_pumping_hours:positive_int:hours,"
    "tariff_cents_per_kwh:decimal:tariff_cents_per_kwh|!2:out_of_range:efficiency must be "
    "positive::efficiency <= 0;hydraulic_kw=Decimal('9.81') * (flow / 3600) * head;"
    "electrical_kw=hydraulic_kw / efficiency;energy_kwh=electrical_kw * water_pumping_hours;"
    "volume_m3=flow * water_pumping_hours|pumping_efficient pumping_wasteful efficiency >= "
    "Decimal('0.65')|hydraulic_kw=v.quantize(hydraulic_kw, '0.0001');"
    "electrical_kw=v.quantize(electrical_kw, '0.0001');volume_m3=v.quantize(volume_m3);"
    "energy_kwh=v.quantize(energy_kwh);specific_energy_kwh_per_m3=v.quantize(energy_kwh / "
    "volume_m3, '0.0001');energy_cost_cents=ceil(energy_kwh * tariff_cents_per_kwh)|Pumping "
    "energy from flow, head and wire-to-water efficiency.",
)


RESOURCE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
