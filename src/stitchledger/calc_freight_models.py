"""Freight and logistics arithmetic for outbound garment shipments.

Sea and air freight, container turnaround, port storage, last-mile
delivery and cross-dock throughput decide what a shipped garment
really costs after the factory gate. These calculators state the
per-carton and per-garment figures the FOB price must carry.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped

C = grouped("planning")


@C("cbm rate_per_cbm:m cartons:i")
def sea_freight_cbm_cost(values: Values) -> CalcResult:
    """Sea freight cost from chargeable volume, per carton.

    Ocean freight is bought by cubic metre; total cost and cost
    per carton state what consolidation saves when cartons cube
    out before they weigh out.
    """
    cbm = values.positive("cbm")
    rate_cents = values.positive_int("rate_per_cbm")
    carton_count = values.positive_int("cartons")
    total_cents = ceil(cbm * rate_cents)
    return "freight_heavy" if total_cents > 500_000 else "freight_standard", {
        "total_cents": total_cents,
        "cents_per_carton": v.quantize(Decimal(total_cents) / carton_count),
        "cbm_per_carton": v.quantize(cbm / carton_count, "0.0001"),
    }


@C("kg air_rate_per_kg:m sea_rate_per_kg:m")
def air_freight_premium(values: Values) -> CalcResult:
    """Air freight premium over sea for the same chargeable weight.

    Flying a late order buys weeks at a multiple of sea cost; the
    premium in cents and as a multiple is the number weighed
    against the late-delivery penalty it avoids.
    """
    weight_kg = values.positive("kg")
    air_rate = values.positive_int("air_rate_per_kg")
    sea_rate = values.positive_int("sea_rate_per_kg")
    air_cents = ceil(weight_kg * air_rate)
    sea_cents = ceil(weight_kg * sea_rate)
    return "premium_steep" if air_cents > sea_cents * 5 else "premium_moderate", {
        "air_cents": air_cents,
        "sea_cents": sea_cents,
        "premium_cents": air_cents - sea_cents,
        "multiple": v.quantize(Decimal(air_cents) / sea_cents) if sea_cents else None,
    }


@C("containers:i cycle_days trips_per_month:i")
def container_turnaround(values: Values) -> CalcResult:
    """Container fleet needed for a monthly trip rate at cycle time.

    Trips times cycle days over the month is the fleet the
    schedule consumes; required containers against the stated
    fleet names the shortfall before bookings fail.
    """
    container_count = values.positive_int("containers")
    cycle_days = values.positive("cycle_days")
    trip_count = values.positive_int("trips_per_month")
    required = ceil(Decimal(trip_count) * cycle_days / 30)
    return "fleet_short" if container_count < required else "fleet_held", {
        "required_containers": required,
        "provided_containers": container_count,
        "utilisation_pct": v.quantize(Decimal(required) * 100 / container_count),
    }


@C("containers:i free_days:i storage_days:i rate_per_day:m")
def port_storage_cost(values: Values) -> CalcResult:
    """Port storage cost after free days, per container and total.

    Storage charges start when free time ends; chargeable days
    times the daily rate is the cost of a slow clearance, stated
    before the invoice arrives.
    """
    container_count = values.positive_int("containers")
    free_days = values.positive_int("free_days")
    storage_days = values.positive_int("storage_days")
    rate_cents = values.positive_int("rate_per_day")
    chargeable_days = max(storage_days - free_days, 0)
    total_cents = chargeable_days * rate_cents * container_count
    return "storage_charged" if chargeable_days else "storage_free", {
        "chargeable_days": chargeable_days,
        "total_cents": total_cents,
        "cents_per_container": chargeable_days * rate_cents,
    }


@C("route_km cost_per_km:m cartons:i")
def last_mile_cost(values: Values) -> CalcResult:
    """Last-mile delivery cost per carton over a stated route.

    Route kilometres times vehicle cost divided by cartons aboard
    is the delivery cost each carton carries; against a full load
    it states what a half-empty truck wastes.
    """
    route_km = values.positive("route_km")
    cost_per_km = values.positive_int("cost_per_km")
    carton_count = values.positive_int("cartons")
    total_cents = ceil(route_km * cost_per_km)
    return "delivery_dear" if total_cents // carton_count > 500 else "delivery_standard", {
        "total_cents": total_cents,
        "cents_per_carton": v.quantize(Decimal(total_cents) / carton_count),
        "km_per_carton": v.quantize(route_km / carton_count, "0.0001"),
    }


@C("cartons:i dock_doors:i hours")
def cross_dock_throughput(values: Values) -> CalcResult:
    """Cross-dock cartons per door-hour against a stated window.

    Cartons through doors in the available hours is the rate the
    dock crew must sustain; per door-hour it compares shifts and
    sites on one figure.
    """
    carton_count = values.positive_int("cartons")
    door_count = values.positive_int("dock_doors")
    window_hours = values.positive("hours")
    rate = Decimal(carton_count) / (door_count * window_hours)
    return "dock_stretched" if rate > 120 else "dock_held", {
        "cartons_per_door_hour": v.quantize(rate),
        "cartons_per_hour": v.quantize(Decimal(carton_count) / window_hours),
        "minutes_per_carton_door": v.quantize(Decimal(60) / rate, "0.0001"),
    }


FREIGHT_MODEL_CALCS: tuple[Calc, ...] = C.calcs
