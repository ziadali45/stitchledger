"""Dye process arithmetic: wash-off water, bath reuse, cycle time, steam for the bath,
machine load planning."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("production")

# Specific heat of water and latent heat of steam, stated once:
# heating one litre by one degree takes 4.186 kJ; condensing one
# kilogram of steam releases about 2.257 MJ at atmospheric pressure.
WATER_KJ_PER_LITRE_DEGREE = Decimal("4.186")
STEAM_MJ_PER_KG = Decimal("2.257")


def _bath_litres(fabric_kg: Decimal, liquor_ratio: Decimal) -> Decimal:
    """Bath volume for a fabric weight at a stated liquor ratio."""
    return fabric_kg * liquor_ratio


@C("fabric_kg liquor_ratio rinses:i hot_wash_ratio=6")
def wash_off_water(values: Values) -> dict[str, object]:
    """Wash-off and rinse water for a dyed batch, per kg of fabric.

    Reactive dyeing wash-off is where the water goes: one hot wash
    at the stated ratio plus cold rinses at the dyeing ratio.
    Litres per kilogram is the figure effluent consent and water
    costing share, so it is stated beside the batch total.
    """
    fabric = values.positive("fabric_kg")
    ratio = values.positive("liquor_ratio")
    rinses = values.integer("rinses")
    hot_ratio = values.positive("hot_wash_ratio")
    if rinses < 0:
        raise out_of_range("rinses must not be negative", field="rinses")
    hot_litres = fabric * hot_ratio
    rinse_litres = fabric * ratio * rinses
    total = hot_litres + rinse_litres
    return verdict_payload(
        "efficient"
        if total / fabric <= 40
        else "standard"
        if total / fabric <= 60
        else "water_heavy",
        hot_wash_litres=v.quantize(hot_litres, "0.1"),
        rinse_litres=v.quantize(rinse_litres, "0.1"),
        total_litres=v.quantize(total, "0.1"),
        litres_per_kg=v.quantize(total / fabric),
    )


@C("bath_litres reuse_cycles:i salt_g_per_litre heating_kwh_per_litre=0.07")
def bath_reuse_saving(values: Values) -> dict[str, object]:
    """Water, salt and heating saved by reusing a standing bath.

    Each reuse cycle saves one bath fill, the salt already dissolved
    in it, and the energy to heat fresh water to dyeing temperature.
    The saving is stated per batch run so it can be weighed against
    the shade-continuity risk a reused bath carries.
    """
    bath = values.positive("bath_litres")
    cycles = values.positive_int("reuse_cycles")
    salt_g = values.decimal("salt_g_per_litre")
    heating = values.decimal("heating_kwh_per_litre")
    return {
        "water_saved_litres": v.quantize(bath * cycles, "0.1"),
        "salt_saved_kg": v.quantize(bath * cycles * salt_g / 1000, "0.001"),
        "heating_saved_kwh": v.quantize(bath * cycles * heating, "0.1"),
        "fills_avoided": cycles,
    }


@C(
    "start_temp_c target_temp_c heat_rate_c_per_minute hold_minutes "
    "cool_rate_c_per_minute drain_minutes=10"
)
def dyeing_cycle_time(values: Values) -> dict[str, object]:
    """Dyeing cycle minutes from heating, hold, cooling and drain.

    Heating and cooling rates, not the hold, usually set machine
    throughput on pale shades. The legs are stated separately so a
    faster heat exchanger can be priced against the minutes it buys.
    A target below the start temperature is a cooling-only cycle and
    the heating leg is zero, never negative.
    """
    start = values.decimal("start_temp_c")
    target = values.positive("target_temp_c")
    heat_rate = values.positive("heat_rate_c_per_minute")
    hold = values.positive("hold_minutes")
    cool_rate = values.positive("cool_rate_c_per_minute")
    drain = values.decimal("drain_minutes")
    rise = max(target - start, Decimal(0))
    fall = max(target - Decimal(40), Decimal(0))
    heating = rise / heat_rate
    cooling = fall / cool_rate
    total = heating + hold + cooling + drain
    return {
        "heating_minutes": v.quantize(heating, "0.1"),
        "hold_minutes": v.quantize(hold, "0.1"),
        "cooling_minutes": v.quantize(cooling, "0.1"),
        "drain_minutes": v.quantize(drain, "0.1"),
        "total_minutes": v.quantize(total, "0.1"),
        "cycles_per_shift": v.quantize(Decimal(480) / total),
    }


@C("bath_litres start_temp_c target_temp_c efficiency_bp:bp=8500")
def steam_for_dye_bath(values: Values) -> dict[str, object]:
    """Steam kilograms to heat a dye bath through a temperature rise.

    Energy is bath litres x 4.186 kJ per degree; steam mass divides
    by the 2.257 MJ/kg latent heat and by boiler/heat-exchanger
    efficiency. The kWh equivalent lets the dyehouse compare steam
    against electric heating on one basis.
    """
    bath = values.positive("bath_litres")
    start = values.decimal("start_temp_c")
    target = values.positive("target_temp_c")
    efficiency = values.bp_frac("efficiency_bp")
    if efficiency <= 0 or efficiency > 1:
        raise out_of_range("efficiency_bp must be within 1..10000", field="efficiency_bp")
    rise = target - start
    if rise < 0:
        raise out_of_range("target_temp_c must not be below start_temp_c", field="target_temp_c")
    energy_mj = bath * WATER_KJ_PER_LITRE_DEGREE * rise / 1000
    steam_kg = energy_mj / STEAM_MJ_PER_KG / efficiency
    return {
        "temperature_rise_c": v.quantize(rise, "0.1"),
        "energy_mj": v.quantize(energy_mj, "0.1"),
        "energy_kwh": v.quantize(energy_mj / Decimal("3.6"), "0.1"),
        "steam_kg": v.quantize(steam_kg, "0.1"),
        "steam_kg_per_1000_litres": v.quantize(steam_kg * 1000 / bath, "0.1"),
    }


@C("machine_capacity_kg fabric_kg liquor_ratio")
def dye_machine_load_plan(values: Values) -> dict[str, object]:
    """Machine load percentage and bath volume for a fabric batch.

    Jet and overflow machines dye level between roughly 70% and 95%
    of rated fabric capacity: underloaded batches waste water and
    chemicals per kilogram, overloaded batches rope-mark. The bath
    volume at the stated ratio is what the water meter will see.
    """
    capacity = values.positive("machine_capacity_kg")
    fabric = values.positive("fabric_kg")
    ratio = values.positive("liquor_ratio")
    load_pct = pct(fabric, capacity)
    verdict = "overloaded" if load_pct > 100 else "optimal" if load_pct >= 70 else "underloaded"
    return verdict_payload(
        verdict,
        load_pct=load_pct,
        bath_litres=v.quantize(_bath_litres(fabric, ratio), "0.1"),
        headroom_kg=v.quantize(capacity - fabric, "0.1"),
        batches_for_1000kg=v.quantize(Decimal(1000) / fabric),
    )


DYE_PROCESS_CALCS: tuple[Calc, ...] = C.calcs
