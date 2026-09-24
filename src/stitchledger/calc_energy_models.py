"""Energy arithmetic: compressed air, motor draw, steam heat, lighting, ventilation,
extraction, generator, diesel."""

from __future__ import annotations

from stitchledger.engine import calcs_from, model_rows

_ENERGY_ROWS_1 = model_rows("planning",
    "lighting-lux-adequacy|fixtures:i lumens_per_fixture:i area_m2 "
    "utilisation_bp:bp=7000 maintenance_bp:bp=8000 target_lux=750|"
    "fixtures:positive_int,lumens:positive_int,area:positive,utilisation:bp_frac,"
    "maintenance:bp_frac,target:positive|!2:out_of_range:utilisation_bp and "
    "maintenance_bp inside 1..10000::not (0 < utilisation <= 1 and 0 < maintenance <= "
    "1);effective=Decimal(lumens) * utilisation * maintenance;lux=Decimal(fixtures) * "
    "effective / area;needed=ceil(target * area / effective)|='lux_adequate' if lux >= "
    "target else 'lux_shortfall'|maintained_lux~0.1=lux;target_lux~0.1=target;"
    "fixtures_needed=needed;extra_fixtures=max(needed - fixtures, 0);"
    "watts_note='lumens stated per fixture, wattage priced elsewhere'|Maintained lux "
    "on the sewing floor against a stated target.",
    "dust-extraction-airflow|hoods:i face_velocity_m_s hood_area_m2 "
    "duct_velocity_m_s=18|hoods:positive_int,face_velocity:positive,hood_area:positive,"
    "duct_velocity:positive|flow=Decimal(hoods) * face_velocity * hood_area;"
    "duct_area=flow / duct_velocity;diameter=(4 * duct_area / "
    "Decimal('3.141592653589793')).sqrt()|='extraction_sized'|"
    "airflow_m3_per_second~0.001=flow;airflow_m3_per_hour~0.1=flow * 3600;"
    "duct_area_m2~0.001=duct_area;duct_diameter_m~0.001=diameter;"
    "duct_diameter_mm~0.1=diameter * 1000|Extraction airflow from hood face velocity, "
    "and duct diameter.",
    "sewing-machine-energy|machines:i motor_kw load_bp:bp=6000 hours_per_day days:i "
    "tariff_cents_per_kwh|machines:positive_int,motor_kw:positive,load:bp_frac,"
    "hours:positive,days:positive_int,tariff:positive|!2:out_of_range:load_bp inside "
    "1..10000 and hours_per_day within 24::load <= 0 or load > 1 or hours > 24;"
    "kwh=Decimal(machines) * motor_kw * load * hours * days|='energy_costed'|"
    "total_kwh~0.1=kwh;kwh_per_machine_day~0.001=kwh / (machines * days);"
    "connected_kw~0.1=Decimal(machines) * motor_kw;"
    "average_draw_kw~0.1=Decimal(machines) * motor_kw * load;"
    "energy_cost_cents=ceil(kwh * tariff)|Sewing-motor energy over a period at stated "
    "load factor.",
    "condensate-return-saving|steam_kg_per_hour return_bp:bp operating_hours:i "
    "feedwater_temp_c=25 condensate_temp_c=80 energy_cost_cents_per_kwh|steam:positive,"
    "returned_share:bp_frac,hours:positive_int,feedwater:decimal,condensate:decimal,"
    "cost:positive|!2:out_of_range:return_bp must be inside "
    "1..10000:return_bp:returned_share <= 0 or returned_share > 1;"
    "!2:out_of_range:condensate_temp_c must exceed feedwater_temp_c::condensate <= "
    "feedwater;returned_kg=steam * returned_share * hours;kwh=returned_kg * "
    "WATER_KJ_PER_LITRE_DEGREE * (condensate - feedwater) / KJ_PER_KWH|return_strong "
    "return_weak returned_share >= Decimal('0.7')|returned_kg~0.1;makeup_kg~0.1=steam "
    "* hours - returned_kg;heat_saved_kwh~0.1=kwh;saving_cents=ceil(kwh * cost);"
    "return_pct~=returned_share * 100|Heat saved by returning condensate instead of "
    "cold makeup.",
)






_ENERGY_ROWS_2 = model_rows("planning",
    "ventilation-air-changes|room_volume_m3 fan_airflow_m3_per_hour fans:i "
    "target_ach=6|volume:positive,airflow:positive,fans:positive_int,target:positive|"
    "ach=Decimal(fans) * airflow / volume;needed=ceil(target * volume / airflow)|"
    "ventilation_adequate ventilation_shortfall ach >= target|"
    "air_changes_per_hour~=ach;target_ach~=target;"
    "total_airflow_m3_per_hour~0.1=Decimal(fans) * airflow;fans_needed=needed;"
    "extra_fans=max(needed - fans, 0)|Air changes per hour against target, fans needed "
    "to reach it.~ACH is total fan airflow over room volume. The fan count that "
    "reaches target at the same unit airflow states whether the gap is one fan or a "
    "redesign.",
    "compressed-air-leak-cost|leak_litres_per_second hours_per_day days_per_year:i "
    "cost_cents_per_m3|leak:positive,hours:positive,days:positive_int,"
    "cost_per_m3:positive|!2:out_of_range:hours_per_day within 24 and days_per_year "
    "within 366:hours > 24 or days > 366;volume_m3=leak * 3600 * hours * days / 1000;"
    "annual_cost=ceil(volume_m3 * cost_per_m3)|material_leak minor_leak volume_m3 >= "
    "10000|annual_volume_m3~0.1=volume_m3;daily_volume_m3~0.1=volume_m3 / days;"
    "annual_cost_cents=annual_cost;monthly_cost_cents=ceil(Decimal(annual_cost) / 12)|"
    "Annual volume and cost of a compressed-air leak.~A leak runs whenever the header "
    "is pressurised, not only when machines sew. Volume is leak rate over pressurised "
    "hours, cost applies the stated delivered-air price per cubic metre.",
    "boiler-blowdown-loss|steam_kg_per_hour blowdown_bp:bp operating_hours:i "
    "makeup_temp_c=25 energy_cost_cents_per_kwh|steam:positive,blowdown:bp_frac,"
    "hours:positive_int,makeup:decimal,cost:positive|!2:out_of_range:blowdown_bp "
    "inside 1..9999, makeup_temp_c inside 0..99:blowdown <= 0 or blowdown >= 1 or "
    "makeup < 0 or (makeup >= 100);blowdown_kg=steam * blowdown * hours;"
    "kwh=blowdown_kg * WATER_KJ_PER_LITRE_DEGREE * (100 - makeup) / KJ_PER_KWH|"
    "blowdown_high blowdown_controlled blowdown > Decimal('0.08')|blowdown_kg~0.1;"
    "heat_loss_kwh~0.1=kwh;heat_loss_cost_cents=ceil(kwh * cost);"
    "blowdown_pct~=blowdown * 100|Heat thrown away in boiler blowdown, on "
    "sensible-heat basis.~Blowdown water leaves near boiling, makeup replaces it cold. "
    "The loss is blowdown mass times 4.186 kJ/kg/C times the rise from makeup "
    "temperature to 100 C, converted at 3600 kJ per kWh. Latent heat is not claimed: "
    "this is the floor of the loss.",
    "diesel-storage-autonomy|tank_litres usable_bp:bp=9000 consumption_litres_per_hour "
    "required_hours=72|tank:positive,usable_share:bp_frac,consumption:positive,"
    "required:positive|!2:out_of_range:usable_bp must be inside "
    "1..10000:usable_bp:usable_share <= 0 or usable_share > 1;usable=tank * "
    "usable_share;autonomy=usable / consumption;shortfall=max(required * consumption - "
    "usable, Decimal(0))|autonomy_met autonomy_shortfall autonomy >= required|"
    "usable_litres~0.1=usable;autonomy_hours~0.1=autonomy;autonomy_days~=autonomy / 24;"
    "required_hours~0.1=required;shortfall_litres~0.1=shortfall;"
    "tank_litres_needed~0.1=required * consumption / usable_share|Generator diesel "
    "autonomy from usable tank volume.~Nameplate tank volume overstates usable fuel: "
    "the unusable heel and expansion space come off first. Shortfall litres price the "
    "additional storage a stated autonomy requirement needs.",
    "generator-load-factor|rated_kw avg_load_kw peak_load_kw hours:i "
    "fuel_litres_per_kwh|rated:positive,average:positive,peak:positive,"
    "hours:positive_int,fuel_rate:positive|!2:out_of_range:peak_load_kw must be at "
    "least avg_load_kw::peak < average;load_factor=average / rated;energy=average * "
    "hours|='overloaded' if peak > rated else 'underloaded' if load_factor < "
    "Decimal('0.3') else 'load_healthy'|load_factor_pct~=load_factor * 100;"
    "peak_share_pct=pct(peak, rated);headroom_kw~0.1=rated - peak;"
    "energy_kwh~0.1=energy;fuel_litres~0.1=energy * fuel_rate|Generator load factor, "
    "peak headroom and fuel over a period.~Diesel sets run badly at both ends: peak "
    "above rating trips, sustained average under roughly a third of rating wet-stacks. "
    "Load factor and peak share name which end the set lives at."
)

ENERGY_MODEL_CALCS = (
    calcs_from(__name__) + _ENERGY_ROWS_1 +
    _ENERGY_ROWS_2
)
