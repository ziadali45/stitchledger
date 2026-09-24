"""Sustainability arithmetic: footprint, water, waste, energy, reuse.

Factors are caller-supplied planning values, never embedded claims:
a buyer audit, a utility bill or a carrier quote owns each factor,
and the calculator only combines them exactly. Verdicts name the
operational consequence (payback absent, discharge over limit,
reuse shortfall) rather than awarding a green label.
"""

from __future__ import annotations

from stitchledger.engine import calcs_from, model_rows

_SUSTAINABILITY_ROWS_1 = model_rows("production",
    "effluent-reuse-balance|inflow_m3_day treatment_loss_bp:bp reuse_demand_m3_day "
    "discharge_limit_m3_day|inflow:positive,loss_fraction:bp_frac,reuse_demand:decimal,"
    "discharge_limit:decimal|!2:out_of_range:treatment_loss_bp must be below "
    "10000::loss_fraction >= 1;treated=inflow * (1 - loss_fraction);reused=min(treated,"
    " reuse_demand);discharge=treated - reused;shortfall=reuse_demand - reused;"
    "verdict='discharge_over_limit' if discharge > discharge_limit else "
    "'reuse_shortfall' if shortfall > 0 else 'effluent_balanced'|=verdict|"
    "inflow_m3_day~0.0001=inflow;treated_m3_day~0.0001=treated;"
    "reused_m3_day~0.0001=reused;discharge_m3_day~0.0001=discharge;"
    "discharge_limit_m3_day~0.0001=discharge_limit;"
    "reuse_shortfall_m3_day~0.0001=shortfall;reuse_share_of_treated_pct=pct(reused, "
    "treated) if treated else None|Daily effluent balance between reuse demand and "
    "discharge cap.~Treated water first serves reuse demand; the remainder is "
    "discharged against the permit limit. Both failure modes are named distinctly "
    "because an over-limit discharge is a permit breach while a reuse shortfall is a "
    "fresh-water purchase.",
    "garment-carbon-footprint|pieces:i fabric_kg_per_piece "
    "fabric_factor_kg_co2e_per_kg energy_kwh_per_piece grid_factor_kg_co2e_per_kwh "
    "packaging_kg_co2e_per_piece|piece_count:positive_int:pieces,"
    "packaging_term:decimal:packaging_kg_co2e_per_piece,"
    "fabric_kg_per_piece:positive:fabric_kg_per_piece,"
    "fabric_factor_kg_co2e_per_kg:decimal:fabric_factor_kg_co2e_per_kg,"
    "energy_kwh_per_piece:decimal:energy_kwh_per_piece,"
    "grid_factor_kg_co2e_per_kwh:decimal:grid_factor_kg_co2e_per_kwh|"
    "fabric_term=fabric_kg_per_piece * fabric_factor_kg_co2e_per_kg;"
    "energy_term=energy_kwh_per_piece * grid_factor_kg_co2e_per_kwh;"
    "per_piece_kg=fabric_term + energy_term + packaging_term;total_kg=per_piece_kg * "
    "piece_count|fabric_dominated balanced_footprint fabric_term > per_piece_kg / 2|"
    "piece_count;fabric_kg_co2e_per_piece~0.0001=fabric_term;"
    "energy_kg_co2e_per_piece~0.0001=energy_term;packaging_term~0.0001;"
    "kg_co2e_per_piece~0.0001=per_piece_kg;total_kg_co2e~=total_kg;"
    "total_tonnes_co2e~0.0001=total_kg / 1000;fabric_share_pct=pct(fabric_term, "
    "per_piece_kg) if per_piece_kg else None|Per-garment and order carbon from fabric, "
    "energy and packaging.",
    "water-recycling-payback|daily_process_water_m3 reuse_bp:bp "
    "water_rate_cents_per_m3 discharge_rate_cents_per_m3 capex_cents:i "
    "operating_days_year:i maintenance_cents_year:i|"
    "daily_water:positive:daily_process_water_m3,reuse_fraction:bp_frac:reuse_bp,"
    "operating_days:positive_int:operating_days_year,capex:decimal:capex_cents,"
    "water_rate_cents_per_m3:decimal:water_rate_cents_per_m3,"
    "discharge_rate_cents_per_m3:decimal:discharge_rate_cents_per_m3,"
    "maintenance_cents_year:decimal:maintenance_cents_year|"
    "!2:out_of_range:reuse_fraction must be inside 1..10000::reuse_fraction <= 0 or "
    "reuse_fraction > 1;reused_daily=daily_water * reuse_fraction;"
    "combined_rate=water_rate_cents_per_m3 + discharge_rate_cents_per_m3;"
    "!2:out_of_range:operating_days must not exceed 366::operating_days > 366;"
    "gross_annual_saving=reused_daily * combined_rate * operating_days;"
    "net_annual_saving=gross_annual_saving - maintenance_cents_year;"
    "payback_years=capex / net_annual_saving if net_annual_saving > 0 else None|"
    "reuse_pays_back no_payback payback_years is not None|"
    "reused_m3_per_day~0.0001=reused_daily;fresh_water_m3_per_day~0.0001=daily_water - "
    "reused_daily;gross_annual_saving_cents~1=gross_annual_saving;"
    "net_annual_saving_cents~1=net_annual_saving;capex~1;"
    "payback_years=v.quantize(payback_years, '0.01') if payback_years is not None else "
    "None|Payback of effluent reuse from avoided purchase and discharge.",
    "waste-diversion-rate|total_waste_kg recycled_kg reused_kg landfill_kg "
    "target_bp:bp|total_waste:positive,recycled:decimal,reused:decimal,"
    "landfill:decimal,target_fraction:bp_frac|accounted=recycled + reused + landfill;"
    "!2:out_of_range:recycled, reused and landfill must not exceed total "
    "waste::accounted > total_waste;diverted=recycled + reused;"
    "diversion_fraction=diverted / total_waste|diversion_target_met "
    "diversion_below_target diversion_fraction >= target_fraction|"
    "total_waste_kg~0.001=total_waste;diverted_kg~0.001=diverted;"
    "landfill_kg~0.001=landfill;unaccounted_kg~0.001=total_waste - accounted;"
    "diversion_rate_pct=pct(diverted, total_waste);target_pct=pct(target_fraction, "
    "Decimal(1))|Diversion rate with the unaccounted remainder named.",
    "packaging-plastic-reduction|pieces:i current_g_per_piece proposed_g_per_piece "
    "resin_factor_kg_co2e_per_kg resin_price_cents_per_kg|piece_count:positive_int,"
    "current_grams:positive,proposed_grams:decimal,resin_factor_kg_co2e_per_kg:decimal,"
    "resin_price_cents_per_kg:decimal|!2:out_of_range:proposed_grams must be below "
    "current_grams::proposed_grams >= current_grams;saved_kg=(current_grams - "
    "proposed_grams) * piece_count / 1000;avoided_kg_co2e=saved_kg * "
    "resin_factor_kg_co2e_per_kg;saving_cents=saved_kg * resin_price_cents_per_kg|"
    "='packaging_lightened'|piece_count;saved_g_per_piece~0.001=current_grams - "
    "proposed_grams;saved_plastic_kg~0.001=saved_kg;avoided_kg_co2e~;"
    "resin_saving_cents~1=saving_cents;reduction_pct=pct(current_grams - "
    "proposed_grams, current_grams)|Plastic, carbon and resin cost saved by lighter "
    "packaging.",
    "transport-mode-shift|tonnes distance_km current_factor_g_per_tonne_km "
    "proposed_factor_g_per_tonne_km current_rate_cents_per_tonne_km "
    "proposed_rate_cents_per_tonne_km|freight_tonnes:positive,lane_distance:positive,"
    "current_factor:positive,proposed_factor:decimal,"
    "current_rate_cents_per_tonne_km:decimal,proposed_rate_cents_per_tonne_km:decimal|"
    "!2:out_of_range:proposed factor must be below the current factor::proposed_factor "
    ">= current_factor;tonne_km=freight_tonnes * lane_distance;current_kg=tonne_km * "
    "current_factor / 1000;proposed_kg=tonne_km * proposed_factor / 1000;"
    "current_cost=tonne_km * current_rate_cents_per_tonne_km;proposed_cost=tonne_km * "
    "proposed_rate_cents_per_tonne_km|shift_saves_both shift_costs_more proposed_cost "
    "<= current_cost|tonne_km~;current_kg_co2e~=current_kg;"
    "proposed_kg_co2e~=proposed_kg;saved_kg_co2e~=current_kg - proposed_kg;"
    "emission_reduction_pct=pct(current_kg - proposed_kg, current_kg);"
    "current_cost_cents~1=current_cost;proposed_cost_cents~1=proposed_cost;"
    "cost_delta_cents~1=proposed_cost - current_cost|Emissions and freight cost of "
    "shifting a lane to another mode.",
    "renewable-electricity-share|total_kwh solar_kwh purchased_renewable_kwh "
    "grid_factor_kg_co2e_per_kwh|total_kwh:positive,solar_kwh:decimal,"
    "purchased_kwh:decimal,grid_factor:decimal|renewable_kwh=solar_kwh + purchased_kwh;"
    "!2:out_of_range:solar plus purchased renewable must not exceed total "
    "kwh::renewable_kwh > total_kwh;residual_kwh=total_kwh - renewable_kwh|"
    "majority_renewable grid_majority renewable_kwh * 2 >= total_kwh|total_kwh~0.001;"
    "renewable_kwh~0.001;residual_grid_kwh~0.001=residual_kwh;"
    "renewable_share_pct=pct(renewable_kwh, total_kwh);avoided_kg_co2e~=renewable_kwh "
    "* grid_factor;residual_kg_co2e~=residual_kwh * grid_factor|Renewable share and "
    "residual grid emissions for a period.",
)


_SUSTAINABILITY_ROWS_2 = model_rows("production",
    "deadstock-reuse-value|fabric_metres usable_bp:bp replacement_rate_cents_per_m "
    "storage_months:i storage_rate_cents_per_m_month testing_cost_cents:i|"
    "fabric_metres:positive:fabric_metres,usable_fraction:bp_frac:usable_bp,"
    "storage_months:positive_int:storage_months,"
    "testing_cost:decimal:testing_cost_cents,"
    "replacement_rate_cents_per_m:decimal:replacement_rate_cents_per_m,"
    "storage_rate_cents_per_m_month:decimal:storage_rate_cents_per_m_month|"
    "!2:out_of_range:usable_fraction must be inside 1..10000::usable_fraction <= 0 or "
    "usable_fraction > 1;usable_metres=fabric_metres * usable_fraction;"
    "gross_value=usable_metres * replacement_rate_cents_per_m;"
    "storage_cost=fabric_metres * storage_months * storage_rate_cents_per_m_month;"
    "net_value=gross_value - storage_cost - testing_cost|reuse_worthwhile "
    "reuse_not_worthwhile net_value > 0|fabric_metres~0.001;usable_metres~0.001;"
    "unusable_metres~0.001=fabric_metres - usable_metres;"
    "gross_replacement_value_cents~1=gross_value;storage_cost_cents~1=storage_cost;"
    "testing_cost~1;net_reuse_value_cents~1=net_value|Net value of reusing deadstock "
    "fabric instead of buying new.",
)


SUSTAINABILITY_MODEL_CALCS = (
    calcs_from(__name__) + _SUSTAINABILITY_ROWS_1 +
    _SUSTAINABILITY_ROWS_2
)
