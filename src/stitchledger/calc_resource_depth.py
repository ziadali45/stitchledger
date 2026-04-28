"""Resource depth: solar, water balance, waste, drums and carbon.

Sustainability totals flatter unless the balance closes: exported
solar is not self-consumed, unaccounted water is a leak until
proven otherwise, sorted waste contaminated at the bay is not
recycled. Energy models sit with planning, sustainability with
production, each stating exact Decimal quantities and verdicts.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import CalcResult, Values, calcs_from, paired_lengths, pct
from stitchledger.engine import planning as E
from stitchledger.engine import production as C
from stitchledger.errors import out_of_range


@C("generated_kwh exported_kwh consumption_kwh")
def solar_self_consumption(values: Values) -> CalcResult:
    """Rooftop solar split between self-use and export.

    Generation alone overstates the saving when midday surplus
    leaves at export value; self-consumed share and solar share
    of total consumption state what the roof actually displaced.
    """
    generated = values.positive("generated_kwh")
    exported = values.decimal("exported_kwh")
    consumption = values.positive("consumption_kwh")
    if exported > generated:
        raise out_of_range("exported_kwh cannot exceed generated_kwh", field="exported_kwh")
    self_used = generated - exported
    if self_used > consumption:
        raise out_of_range(
            "self-consumed solar cannot exceed consumption_kwh", field="consumption_kwh"
        )
    self_share = pct(self_used, generated)
    if self_share >= 85:
        verdict = "solar_self_used"
    elif self_share >= 60:
        verdict = "solar_partly_exported"
    else:
        verdict = "solar_export_heavy"
    return verdict, { "generated_kwh": v.quantize(generated),
        "self_consumed_kwh": v.quantize(self_used),
        "exported_kwh": v.quantize(exported),
        "self_consumption_pct": self_share,
        "solar_share_of_consumption_pct": pct(self_used, consumption),
        "grid_import_kwh": v.quantize(consumption - self_used),
    }


@C("intake_m3 process_m3 domestic_m3 recycled_m3")
def water_meter_balance(values: Values) -> CalcResult:
    """Site water balance: intake against accounted uses.

    Process, domestic and recycled flows must account for the
    intake; the unaccounted remainder is stated as a share of
    intake so a growing leak cannot hide inside a growing total.
    """
    intake = values.positive("intake_m3")
    process = values.decimal("process_m3")
    domestic = values.decimal("domestic_m3")
    recycled = values.decimal("recycled_m3")
    accounted = process + domestic
    unaccounted = intake - accounted
    if unaccounted < 0:
        raise out_of_range("accounted uses exceed intake_m3", field="process_m3")
    unaccounted_share = pct(unaccounted, intake)
    if unaccounted_share <= 2:
        verdict = "water_balance_closed"
    elif unaccounted_share <= 8:
        verdict = "water_balance_watch"
    else:
        verdict = "water_unaccounted_high"
    return verdict, { "intake_m3": v.quantize(intake),
        "accounted_m3": v.quantize(accounted),
        "unaccounted_m3": v.quantize(unaccounted),
        "unaccounted_pct": unaccounted_share,
        "process_share_pct": pct(process, intake),
        "recycled_share_of_process_pct": pct(recycled, process) if process else Decimal("0.00"),
    }


@C("total_waste_kg sorted_kg contaminated_kg")
def waste_segregation_quality(values: Values) -> CalcResult:
    """Sorted waste quality after contamination is taken out.

    Diversion claims count what was sorted; recyclers accept
    what is clean. Contamination share of the sorted stream and
    clean diversion of the total state the honest figure.
    """
    total = values.positive("total_waste_kg")
    sorted_kg = values.decimal("sorted_kg")
    contaminated = values.decimal("contaminated_kg")
    if sorted_kg > total:
        raise out_of_range("sorted_kg cannot exceed total_waste_kg", field="sorted_kg")
    if contaminated > sorted_kg:
        raise out_of_range("contaminated_kg cannot exceed sorted_kg", field="contaminated_kg")
    clean = sorted_kg - contaminated
    contamination = pct(contaminated, sorted_kg) if sorted_kg else Decimal("0.00")
    if contamination <= 5:
        verdict = "segregation_clean"
    elif contamination <= 15:
        verdict = "segregation_watch"
    else:
        verdict = "segregation_contaminated"
    return verdict, { "total_waste_kg": v.quantize(total),
        "sorted_kg": v.quantize(sorted_kg),
        "clean_recyclable_kg": v.quantize(clean),
        "contamination_pct": contamination,
        "clean_diversion_pct": pct(clean, total),
        "landfill_kg": v.quantize(total - clean),
    }


@C("drums_received:i drums_returned:i drums_in_use:i deposit_cents:i")
def chemical_drum_return(values: Values) -> CalcResult:
    """Chemical drum returns against deposits still at risk.

    Drums neither returned nor in use are deposits walking away;
    the unaccounted count and its deposit value state the chase
    list before the supplier writes the balance off.
    """
    received = values.positive_int("drums_received")
    returned = values.nonnegative_int("drums_returned")
    in_use = values.nonnegative_int("drums_in_use")
    deposit = values.nonnegative_int("deposit_cents")
    if returned + in_use > received:
        raise out_of_range("returned plus in-use exceeds drums_received", field="drums_in_use")
    unaccounted = received - returned - in_use
    if unaccounted == 0:
        verdict = "drums_accounted"
    elif unaccounted * 10 <= received:
        verdict = "drums_chase"
    else:
        verdict = "drums_leaking"
    return verdict, { "drums_received": received,
        "drums_returned": returned,
        "return_pct": pct(Decimal(returned), Decimal(received)),
        "drums_in_use": in_use,
        "drums_unaccounted": unaccounted,
        "deposit_at_risk_cents": unaccounted * deposit,
    }


@C("emissions_tonnes:t production_units:t")
def carbon_intensity_trend(values: Values) -> CalcResult:
    """Carbon intensity per unit across periods, first to last.

    Absolute emissions fall when orders fall; intensity per
    produced unit separates efficiency from volume, and the
    worst period is stated beside the trend it might contradict.
    """
    emissions = values.decimal_list("emissions_tonnes")
    units = values.decimal_list("production_units")
    periods = paired_lengths(emissions, units, "emissions_tonnes/production_units")
    if periods < 2:
        raise out_of_range("at least two periods are needed", field="emissions_tonnes")
    if any(entry <= 0 for entry in units):
        raise out_of_range("production_units entries must be positive", field="production_units")
    intensities = [
        tonnes * 1000 / made
        for tonnes, made in zip(emissions, units, strict=True)
    ]
    change = (
        pct(intensities[-1] - intensities[0], intensities[0])
        if intensities[0] > 0 else Decimal("0.00")
    )
    if intensities[-1] < intensities[0]:
        verdict = "intensity_falling"
    elif intensities[-1] > intensities[0]:
        verdict = "intensity_rising"
    else:
        verdict = "intensity_flat"
    return verdict, { "periods": periods,
        "first_intensity_kg_per_unit": v.quantize(intensities[0], "0.0001"),
        "last_intensity_kg_per_unit": v.quantize(intensities[-1], "0.0001"),
        "worst_intensity_kg_per_unit": v.quantize(max(intensities), "0.0001"),
        "intensity_change_pct": change,
        "total_emissions_tonnes": v.quantize(sum(emissions, Decimal(0))),
    }



@E("peak_kw target_kw shaveable_kw:t")
def peak_demand_shaving(values: Values) -> CalcResult:
    """Peak demand against the loads that can actually be shaved.

    Demand charges follow the highest interval, so shaveable
    load is summed only from named deferrable loads and the
    achievable peak is stated against the target it must beat.
    """
    peak = values.positive("peak_kw")
    target = values.positive("target_kw")
    shaveable = values.decimal_list("shaveable_kw")
    if target >= peak:
        raise out_of_range("target_kw must sit below peak_kw", field="target_kw")
    total_shaveable = sum(shaveable, Decimal(0))
    needed = peak - target
    achievable = peak - min(total_shaveable, needed)
    if total_shaveable >= needed:
        verdict = "peak_shavable"
    elif total_shaveable * 2 >= needed:
        verdict = "peak_partly_shavable"
    else:
        verdict = "peak_stuck"
    return verdict, { "peak_kw": v.quantize(peak),
        "target_kw": v.quantize(target),
        "shaving_needed_kw": v.quantize(needed),
        "shaveable_kw": v.quantize(total_shaveable),
        "achievable_peak_kw": v.quantize(achievable),
        "shaving_cover_pct": pct(total_shaveable, needed),
    }


@E("header_bar end_bar pipe_length_m")
def compressed_air_pressure_drop(values: Values) -> CalcResult:
    """Pressure lost between compressor header and point of use.

    Drop per hundred metres separates a long run from a leaking
    or undersized one; the end pressure share states what the
    tools actually receive of what the compressor made.
    """
    header = values.positive("header_bar")
    end = values.positive("end_bar")
    length = values.positive("pipe_length_m")
    if end > header:
        raise out_of_range("end_bar cannot exceed header_bar", field="end_bar")
    drop = header - end
    per_hundred = drop * 100 / length
    if per_hundred <= Decimal("0.1"):
        verdict = "pressure_drop_low"
    elif per_hundred <= Decimal("0.3"):
        verdict = "pressure_drop_watch"
    else:
        verdict = "pressure_drop_high"
    return verdict, { "header_bar": v.quantize(header),
        "end_bar": v.quantize(end),
        "drop_bar": v.quantize(drop),
        "drop_per_100m_bar": v.quantize(per_hundred, "0.0001"),
        "end_pressure_pct": pct(end, header),
        "pipe_length_m": v.quantize(length),
    }


@E("rated_kw load_bp:bp hours tariff_cents_per_kwh")
def motor_part_load_cost(values: Values) -> CalcResult:
    """Motor running cost at its actual part load.

    Nameplate kilowatts overstate a lightly loaded motor and
    hide an overloaded one; load band, energy and cost are
    stated together so resizing is argued from numbers.
    """
    rated = values.positive("rated_kw")
    load_bp = values.integer("load_bp")
    hours = values.positive("hours")
    tariff = values.decimal("tariff_cents_per_kwh")
    draw_kw = rated * Decimal(load_bp) / 10_000
    energy = draw_kw * hours
    if load_bp > 10_000:
        verdict = "motor_overloaded"
    elif load_bp >= 6000:
        verdict = "motor_well_loaded"
    elif load_bp >= 3500:
        verdict = "motor_part_loaded"
    else:
        verdict = "motor_oversized"
    return verdict, { "rated_kw": v.quantize(rated),
        "draw_kw": v.quantize(draw_kw),
        "load_pct": v.quantize(Decimal(load_bp) / 100),
        "energy_kwh": v.quantize(energy),
        "running_cost_cents": v.quantize(energy * tariff, "1"),
        "spare_kw": v.quantize(rated - draw_kw),
    }


@E("volume_m3 chemical_cents:i energy_kwh tariff_cents_per_kwh "
   "sludge_kg disposal_cents_per_kg budget_cents:i")
def effluent_treatment_cost(values: Values) -> CalcResult:
    """Effluent treatment cost built from its three real inputs.

    Chemicals, energy and sludge disposal are summed before the
    per-cubic-metre figure is quoted, so a cheap chemical bill
    cannot hide an expensive sludge contract in the unit cost.
    """
    volume = values.positive("volume_m3")
    chemicals = values.nonnegative_int("chemical_cents")
    energy = values.decimal("energy_kwh")
    tariff = values.decimal("tariff_cents_per_kwh")
    sludge = values.decimal("sludge_kg")
    disposal_rate = values.decimal("disposal_cents_per_kg")
    budget = values.positive_int("budget_cents")
    energy_cost = energy * tariff
    sludge_cost = sludge * disposal_rate
    total = Decimal(chemicals) + energy_cost + sludge_cost
    if total > budget:
        verdict = "treatment_over_budget"
    elif total * 10 >= budget * 9:
        verdict = "treatment_tight"
    else:
        verdict = "treatment_within_budget"
    return verdict, { "volume_m3": v.quantize(volume),
        "chemical_cents": chemicals,
        "energy_cost_cents": v.quantize(energy_cost, "1"),
        "sludge_cost_cents": v.quantize(sludge_cost, "1"),
        "total_cost_cents": v.quantize(total, "1"),
        "cost_per_m3_cents": v.quantize(total / volume),
        "budget_use_pct": pct(total, Decimal(budget)),
    }


@E("recovered_kw hours_per_year:i tariff_cents_per_kwh capex_cents:i")
def heat_recovery_payback(values: Values) -> CalcResult:
    """Waste-heat recovery saving and payback from recovered power.

    Saving counts only the hours the recovered heat displaces
    bought energy; payback in months is stated beside the
    annual saving so a long-life asset is not judged on year one.
    """
    recovered = values.positive("recovered_kw")
    hours = values.positive_int("hours_per_year")
    tariff = values.decimal("tariff_cents_per_kwh")
    capex = values.positive_int("capex_cents")
    if hours > 8760:
        raise out_of_range("hours_per_year cannot exceed 8760", field="hours_per_year")
    annual_kwh = recovered * hours
    annual_saving = annual_kwh * tariff
    if annual_saving <= 0:
        raise out_of_range("tariff must price the saving above zero",
                            field="tariff_cents_per_kwh")
    payback_months = Decimal(capex) * 12 / annual_saving
    if payback_months <= 24:
        verdict = "recovery_fast_payback"
    elif payback_months <= 60:
        verdict = "recovery_workable"
    else:
        verdict = "recovery_slow"
    return verdict, { "recovered_kw": v.quantize(recovered),
        "annual_recovered_kwh": v.quantize(annual_kwh),
        "annual_saving_cents": v.quantize(annual_saving, "1"),
        "capex_cents": capex,
        "payback_months": v.quantize(payback_months),
        "five_year_net_cents": v.quantize(annual_saving * 5 - capex, "1"),
    }


_ALL_RESOURCE = calcs_from(__name__)
SUSTAINABILITY_DEPTH_CALCS = tuple(
    calc for calc in _ALL_RESOURCE if calc.group == "production"
)
ENERGY_DEPTH_CALCS = tuple(calc for calc in _ALL_RESOURCE if calc.group == "planning")
