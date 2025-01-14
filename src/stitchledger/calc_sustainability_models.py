"""Sustainability arithmetic: footprint, water, waste, energy, reuse.

Factors are caller-supplied planning values, never embedded claims:
a buyer audit, a utility bill or a carrier quote owns each factor,
and the calculator only combines them exactly. Verdicts name the
operational consequence (payback absent, discharge over limit,
reuse shortfall) rather than awarding a green label.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, grouped, pct
from stitchledger.errors import unusable
from stitchledger.render import verdict_payload

C = grouped("production")


@C(
    "pieces:i fabric_kg_per_piece fabric_factor_kg_co2e_per_kg"
    " energy_kwh_per_piece grid_factor_kg_co2e_per_kwh"
    " packaging_kg_co2e_per_piece"
)
def garment_carbon_footprint(values: Values) -> dict[str, object]:
    """Per-garment and order carbon from fabric, energy and packaging.

    Fabric mass times its fibre factor usually dominates a basic
    garment, while sewing energy follows the grid factor; keeping
    the three terms separate shows which lever a reduction plan
    actually pulls. Totals scale linearly with pieces because no
    fixed overhead allocation is hidden inside the per-piece terms.
    """
    piece_count = values.positive_int("pieces")
    fabric_term = values.positive("fabric_kg_per_piece") * values.decimal(
        "fabric_factor_kg_co2e_per_kg"
    )
    energy_term = values.decimal("energy_kwh_per_piece") * values.decimal(
        "grid_factor_kg_co2e_per_kwh"
    )
    packaging_term = values.decimal("packaging_kg_co2e_per_piece")
    per_piece_kg = fabric_term + energy_term + packaging_term
    total_kg = per_piece_kg * piece_count
    return verdict_payload(
        "fabric_dominated" if fabric_term > per_piece_kg / 2 else "balanced_footprint",
        pieces=piece_count,
        fabric_kg_co2e_per_piece=v.quantize(fabric_term, "0.0001"),
        energy_kg_co2e_per_piece=v.quantize(energy_term, "0.0001"),
        packaging_kg_co2e_per_piece=v.quantize(packaging_term, "0.0001"),
        kg_co2e_per_piece=v.quantize(per_piece_kg, "0.0001"),
        total_kg_co2e=v.quantize(total_kg),
        total_tonnes_co2e=v.quantize(total_kg / 1000, "0.0001"),
        fabric_share_pct=pct(fabric_term, per_piece_kg) if per_piece_kg else None,
    )


@C(
    "daily_process_water_m3 reuse_bp:bp water_rate_cents_per_m3"
    " discharge_rate_cents_per_m3 capex_cents:i operating_days_year:i"
    " maintenance_cents_year:i"
)
def water_recycling_payback(values: Values) -> dict[str, object]:
    """Payback of effluent reuse from avoided purchase and discharge.

    Every reused cubic metre saves both the incoming water tariff
    and the discharge tariff, which is why reuse beats conservation
    alone at dyehouse volumes. Maintenance is charged against the
    saving before payback, and a non-positive net saving reports no
    payback instead of a negative year count.
    """
    daily_water = values.positive("daily_process_water_m3")
    reuse_fraction = values.bp_frac("reuse_bp")
    if reuse_fraction <= 0 or reuse_fraction > 1:
        raise unusable("out_of_range", "reuse_bp must be inside 1..10000")
    reused_daily = daily_water * reuse_fraction
    combined_rate = values.decimal("water_rate_cents_per_m3") + values.decimal(
        "discharge_rate_cents_per_m3"
    )
    operating_days = values.positive_int("operating_days_year")
    if operating_days > 366:
        raise unusable("out_of_range", "operating_days_year must not exceed 366")
    gross_annual_saving = reused_daily * combined_rate * operating_days
    net_annual_saving = gross_annual_saving - values.decimal("maintenance_cents_year")
    capex = values.decimal("capex_cents")
    payback_years = capex / net_annual_saving if net_annual_saving > 0 else None
    return verdict_payload(
        "reuse_pays_back" if payback_years is not None else "no_payback",
        reused_m3_per_day=v.quantize(reused_daily, "0.0001"),
        fresh_water_m3_per_day=v.quantize(daily_water - reused_daily, "0.0001"),
        gross_annual_saving_cents=v.quantize(gross_annual_saving, "1"),
        net_annual_saving_cents=v.quantize(net_annual_saving, "1"),
        capex_cents=v.quantize(capex, "1"),
        payback_years=v.quantize(payback_years, "0.01") if payback_years is not None else None,
    )


@C("total_waste_kg recycled_kg reused_kg landfill_kg target_bp:bp")
def waste_diversion_rate(values: Values) -> dict[str, object]:
    """Diversion rate with the unaccounted remainder named.

    Recycled plus reused over total waste is the audited diversion
    figure; landfill and any unaccounted mass stay visible so the
    rate cannot be flattered by dropping a stream. Streams summing
    past the total are refused as a weighing error, not clamped.
    """
    total_waste = values.positive("total_waste_kg")
    recycled = values.decimal("recycled_kg")
    reused = values.decimal("reused_kg")
    landfill = values.decimal("landfill_kg")
    accounted = recycled + reused + landfill
    if accounted > total_waste:
        raise unusable("out_of_range", "recycled, reused and landfill must not exceed total waste")
    diverted = recycled + reused
    target_fraction = values.bp_frac("target_bp")
    diversion_fraction = diverted / total_waste
    return verdict_payload(
        "diversion_target_met"
        if diversion_fraction >= target_fraction
        else "diversion_below_target",
        total_waste_kg=v.quantize(total_waste, "0.001"),
        diverted_kg=v.quantize(diverted, "0.001"),
        landfill_kg=v.quantize(landfill, "0.001"),
        unaccounted_kg=v.quantize(total_waste - accounted, "0.001"),
        diversion_rate_pct=pct(diverted, total_waste),
        target_pct=pct(target_fraction, Decimal(1)),
    )


@C(
    "pieces:i current_g_per_piece proposed_g_per_piece"
    " resin_factor_kg_co2e_per_kg resin_price_cents_per_kg"
)
def packaging_plastic_reduction(values: Values) -> dict[str, object]:
    """Plastic, carbon and resin cost saved by lighter packaging.

    Grams per piece look trivial until multiplied by an order book;
    the saving is stated in kilograms, avoided resin carbon and
    purchase cents together so packaging engineering and costing
    argue from one number. A heavier proposal is refused here and
    belongs in a protection calculation instead.
    """
    piece_count = values.positive_int("pieces")
    current_grams = values.positive("current_g_per_piece")
    proposed_grams = values.decimal("proposed_g_per_piece")
    if proposed_grams >= current_grams:
        raise unusable("out_of_range", "proposed_g_per_piece must be below current_g_per_piece")
    saved_kg = (current_grams - proposed_grams) * piece_count / 1000
    avoided_kg_co2e = saved_kg * values.decimal("resin_factor_kg_co2e_per_kg")
    saving_cents = saved_kg * values.decimal("resin_price_cents_per_kg")
    return verdict_payload(
        "packaging_lightened",
        pieces=piece_count,
        saved_g_per_piece=v.quantize(current_grams - proposed_grams, "0.001"),
        saved_plastic_kg=v.quantize(saved_kg, "0.001"),
        avoided_kg_co2e=v.quantize(avoided_kg_co2e),
        resin_saving_cents=v.quantize(saving_cents, "1"),
        reduction_pct=pct(current_grams - proposed_grams, current_grams),
    )


@C(
    "tonnes distance_km current_factor_g_per_tonne_km"
    " proposed_factor_g_per_tonne_km current_rate_cents_per_tonne_km"
    " proposed_rate_cents_per_tonne_km"
)
def transport_mode_shift(values: Values) -> dict[str, object]:
    """Emissions and freight cost of shifting a lane to another mode.

    Tonne-kilometres are the common denominator between an air lane
    and a sea or rail alternative; factors arrive from the carrier
    or buyer methodology. Cost is reported beside carbon because a
    shift that saves emissions but misses the delivery window shows
    up here as a rate change, not a surprise later.
    """
    freight_tonnes = values.positive("tonnes")
    lane_distance = values.positive("distance_km")
    current_factor = values.positive("current_factor_g_per_tonne_km")
    proposed_factor = values.decimal("proposed_factor_g_per_tonne_km")
    if proposed_factor >= current_factor:
        raise unusable("out_of_range", "proposed factor must be below the current factor")
    tonne_km = freight_tonnes * lane_distance
    current_kg = tonne_km * current_factor / 1000
    proposed_kg = tonne_km * proposed_factor / 1000
    current_cost = tonne_km * values.decimal("current_rate_cents_per_tonne_km")
    proposed_cost = tonne_km * values.decimal("proposed_rate_cents_per_tonne_km")
    return verdict_payload(
        "shift_saves_both" if proposed_cost <= current_cost else "shift_costs_more",
        tonne_km=v.quantize(tonne_km),
        current_kg_co2e=v.quantize(current_kg),
        proposed_kg_co2e=v.quantize(proposed_kg),
        saved_kg_co2e=v.quantize(current_kg - proposed_kg),
        emission_reduction_pct=pct(current_kg - proposed_kg, current_kg),
        current_cost_cents=v.quantize(current_cost, "1"),
        proposed_cost_cents=v.quantize(proposed_cost, "1"),
        cost_delta_cents=v.quantize(proposed_cost - current_cost, "1"),
    )


@C("total_kwh solar_kwh purchased_renewable_kwh grid_factor_kg_co2e_per_kwh")
def renewable_electricity_share(values: Values) -> dict[str, object]:
    """Renewable share and residual grid emissions for a period.

    Rooftop solar and purchased renewable certificates both count
    toward the share a buyer audit recognises, but they are kept as
    separate inputs because only one survives a change of supplier.
    Claiming more renewable energy than total consumption is a
    metering error and is refused, never capped at one hundred.
    """
    total_kwh = values.positive("total_kwh")
    solar_kwh = values.decimal("solar_kwh")
    purchased_kwh = values.decimal("purchased_renewable_kwh")
    renewable_kwh = solar_kwh + purchased_kwh
    if renewable_kwh > total_kwh:
        raise unusable("out_of_range", "solar plus purchased renewable must not exceed total kwh")
    grid_factor = values.decimal("grid_factor_kg_co2e_per_kwh")
    residual_kwh = total_kwh - renewable_kwh
    return verdict_payload(
        "majority_renewable" if renewable_kwh * 2 >= total_kwh else "grid_majority",
        total_kwh=v.quantize(total_kwh, "0.001"),
        renewable_kwh=v.quantize(renewable_kwh, "0.001"),
        residual_grid_kwh=v.quantize(residual_kwh, "0.001"),
        renewable_share_pct=pct(renewable_kwh, total_kwh),
        avoided_kg_co2e=v.quantize(renewable_kwh * grid_factor),
        residual_kg_co2e=v.quantize(residual_kwh * grid_factor),
    )


@C("inflow_m3_day treatment_loss_bp:bp reuse_demand_m3_day discharge_limit_m3_day")
def effluent_reuse_balance(values: Values) -> dict[str, object]:
    """Daily effluent balance between reuse demand and discharge cap.

    Treated water first serves reuse demand; the remainder is
    discharged against the permit limit. Both failure modes are
    named distinctly because an over-limit discharge is a permit
    breach while a reuse shortfall is a fresh-water purchase.
    """
    inflow = values.positive("inflow_m3_day")
    loss_fraction = values.bp_frac("treatment_loss_bp")
    if loss_fraction >= 1:
        raise unusable("out_of_range", "treatment_loss_bp must be below 10000")
    treated = inflow * (1 - loss_fraction)
    reuse_demand = values.decimal("reuse_demand_m3_day")
    discharge_limit = values.decimal("discharge_limit_m3_day")
    reused = min(treated, reuse_demand)
    discharge = treated - reused
    shortfall = reuse_demand - reused
    if discharge > discharge_limit:
        balance_verdict = "discharge_over_limit"
    elif shortfall > 0:
        balance_verdict = "reuse_shortfall"
    else:
        balance_verdict = "effluent_balanced"
    return verdict_payload(
        balance_verdict,
        inflow_m3_day=v.quantize(inflow, "0.0001"),
        treated_m3_day=v.quantize(treated, "0.0001"),
        reused_m3_day=v.quantize(reused, "0.0001"),
        discharge_m3_day=v.quantize(discharge, "0.0001"),
        discharge_limit_m3_day=v.quantize(discharge_limit, "0.0001"),
        reuse_shortfall_m3_day=v.quantize(shortfall, "0.0001"),
        reuse_share_of_treated_pct=pct(reused, treated) if treated else None,
    )


@C(
    "fabric_metres usable_bp:bp replacement_rate_cents_per_m"
    " storage_months:i storage_rate_cents_per_m_month testing_cost_cents:i"
)
def deadstock_reuse_value(values: Values) -> dict[str, object]:
    """Net value of reusing deadstock fabric instead of buying new.

    Only the usable share after shade and defect sorting offsets a
    purchase; storage already paid for the holding period and the
    retest bill are charged against that offset. A negative net
    says sell or donate the roll rather than design around it.
    """
    fabric_metres = values.positive("fabric_metres")
    usable_fraction = values.bp_frac("usable_bp")
    if usable_fraction <= 0 or usable_fraction > 1:
        raise unusable("out_of_range", "usable_bp must be inside 1..10000")
    usable_metres = fabric_metres * usable_fraction
    gross_value = usable_metres * values.decimal("replacement_rate_cents_per_m")
    storage_months = values.positive_int("storage_months")
    storage_cost = fabric_metres * storage_months * values.decimal("storage_rate_cents_per_m_month")
    testing_cost = values.decimal("testing_cost_cents")
    net_value = gross_value - storage_cost - testing_cost
    return verdict_payload(
        "reuse_worthwhile" if net_value > 0 else "reuse_not_worthwhile",
        fabric_metres=v.quantize(fabric_metres, "0.001"),
        usable_metres=v.quantize(usable_metres, "0.001"),
        unusable_metres=v.quantize(fabric_metres - usable_metres, "0.001"),
        gross_replacement_value_cents=v.quantize(gross_value, "1"),
        storage_cost_cents=v.quantize(storage_cost, "1"),
        testing_cost_cents=v.quantize(testing_cost, "1"),
        net_reuse_value_cents=v.quantize(net_value, "1"),
    )


SUSTAINABILITY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
