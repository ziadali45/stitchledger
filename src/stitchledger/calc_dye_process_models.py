"""Dye process arithmetic: wash-off water, bath reuse, cycle time, steam for the bath,
machine load planning."""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("production")


C.models(
    "dyeing-cycle-time|"
    "start_temp_c target_temp_c heat_rate_c_per_minute hold_minutes cool_rate_c_per_minute "
    "drain_minutes=10|"
    "start:decimal:start_temp_c,target:positive:target_temp_c,"
    "heat_rate:positive:heat_rate_c_per_minute,hold:positive:hold_minutes,"
    "cool_rate:positive:cool_rate_c_per_minute,drain:decimal:drain_minutes|"
    "rise=max(target - start, Decimal(0));fall=max(target - Decimal(40), Decimal(0));"
    "heating=rise / heat_rate;cooling=fall / cool_rate;"
    "total=heating + hold + cooling + drain|-|heating_minutes=v.quantize(heating, '0.1');"
    "hold_minutes=v.quantize(hold, '0.1');cooling_minutes=v.quantize(cooling, '0.1');"
    "drain_minutes=v.quantize(drain, '0.1');total_minutes=v.quantize(total, '0.1');"
    "cycles_per_shift=v.quantize(Decimal(480) / total)|"
    "Dyeing cycle minutes from heating, hold, cooling and drain.",
    "dye-machine-load-plan|machine_capacity_kg fabric_kg liquor_ratio|"
    "capacity:positive:machine_capacity_kg,fabric:positive:fabric_kg,ratio:positive:liquor_ratio|"
    "load_pct=pct(fabric, capacity);"
    "verdict='overloaded' if load_pct > 100 else 'optimal' if load_pct >= 70 else 'underloaded'|"
    "=verdict|load_pct=load_pct;bath_litres=v.quantize(bath_litres(fabric, ratio), '0.1');"
    "headroom_kg=v.quantize(capacity - fabric, '0.1');"
    "batches_for_1000kg=v.quantize(Decimal(1000) / fabric)|"
    "Machine load percentage and bath volume for a fabric batch.",
    "bath-reuse-saving|bath_litres reuse_cycles:i salt_g_per_litre heating_kwh_per_litre=0.07|"
    "bath:positive:bath_litres,cycles:positive_int:reuse_cycles,"
    "salt_g:decimal:salt_g_per_litre,heating:decimal:heating_kwh_per_litre|-|-|"
    "water_saved_litres=v.quantize(bath * cycles, '0.1');salt_saved_kg=v.quantize(bath * "
    "cycles * salt_g / 1000, '0.001');heating_saved_kwh=v.quantize(bath * cycles * heating, "
    "'0.1');fills_avoided=cycles|Water, salt and heating saved by reusing a standing "
    "bath.~Each reuse cycle saves one bath fill, the salt already dissolved in it, and the "
    "energy to heat fresh water to dyeing temperature. The saving is stated per batch run so "
    "it can be weighed against the shade-continuity risk a reused bath carries.",
    "steam-for-dye-bath|bath_litres start_temp_c target_temp_c efficiency_bp:bp=8500|"
    "bath:positive:bath_litres,start:decimal:start_temp_c,target:positive:target_temp_c,"
    "efficiency:bp_frac:efficiency_bp|!2:out_of_range:efficiency_bp must be within "
    "1..10000:efficiency_bp:efficiency <= 0 or efficiency > 1;rise=target - start;"
    "!2:out_of_range:target_temp_c must not be below start_temp_c:target_temp_c:rise < 0;"
    "energy_mj=bath * WATER_KJ_PER_LITRE_DEGREE * rise / 1000;steam_kg=energy_mj / "
    "STEAM_MJ_PER_KG / efficiency|-|temperature_rise_c=v.quantize(rise, '0.1');"
    "energy_mj=v.quantize(energy_mj, '0.1');energy_kwh=v.quantize(energy_mj / Decimal('3.6'), "
    "'0.1');steam_kg=v.quantize(steam_kg, '0.1');steam_kg_per_1000_litres=v.quantize(steam_kg "
    "* 1000 / bath, '0.1')|Steam kilograms to heat a dye bath through a temperature "
    "rise.~Energy is bath litres x 4.186 kJ per degree, steam mass divides by the 2.257 MJ/kg "
    "latent heat and by boiler/heat-exchanger efficiency. The kWh equivalent lets the dyehouse "
    "compare steam against electric heating on one basis.",
    "wash-off-water|fabric_kg liquor_ratio rinses:i hot_wash_ratio=6|fabric:positive:fabric_kg,"
    "ratio:positive:liquor_ratio,rinses:integer:rinses,hot_ratio:positive:hot_wash_ratio|"
    "!2:out_of_range:rinses must not be negative:rinses:rinses < 0;hot_litres=fabric * "
    "hot_ratio;rinse_litres=fabric * ratio * rinses;total=hot_litres + rinse_litres|"
    "='efficient' if total / fabric <= 40 else 'standard' if total / fabric <= 60 else "
    "'water_heavy'|hot_wash_litres=v.quantize(hot_litres, '0.1');"
    "rinse_litres=v.quantize(rinse_litres, '0.1');total_litres=v.quantize(total, '0.1');"
    "litres_per_kg=v.quantize(total / fabric)|Wash-off and rinse water for a dyed batch, per "
    "kg of fabric.~Reactive dyeing wash-off is where the water goes: one hot wash at the "
    "stated ratio plus cold rinses at the dyeing ratio. Litres per kilogram is the figure "
    "effluent consent and water costing share, so it is stated beside the batch total."
)

DYE_PROCESS_CALCS: tuple[Calc, ...] = C.calcs
