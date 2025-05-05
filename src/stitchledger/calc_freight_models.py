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
from stitchledger.errors import out_of_range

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


@C("cartons:i cartons_per_pallet:i pallets:i")
def pallet_capacity_plan(values: Values) -> CalcResult:
    """Pallets required for a carton count against pallets provided.

    Cartons per pallet is set by footprint and stack height;
    required pallets against provided states whether the loading
    plan fits the pallet pool or rents more.
    """
    carton_count = values.positive_int("cartons")
    per_pallet = values.positive_int("cartons_per_pallet")
    pallet_count = values.positive_int("pallets")
    required = ceil(Decimal(carton_count) / per_pallet)
    return "pallets_short" if pallet_count < required else "pallets_held", {
        "required_pallets": required,
        "provided_pallets": pallet_count,
        "cartons_on_last_pallet": carton_count - (required - 1) * per_pallet,
    }


@C("value:m duty_bp:bp freight:m")
def landed_cost_buildup(values: Values) -> CalcResult:
    """Landed cost from goods value, duty share and freight.

    Duty applies to the customs value; freight adds after duty.
    Landed total and uplift share state what the buyer-side cost
    really is against the invoice price.
    """
    value_cents = values.positive_int("value")
    duty_share = values.bp_frac("duty_bp")
    freight_cents = values.integer("freight")
    duty_cents = ceil(Decimal(value_cents) * duty_share)
    landed_cents = value_cents + duty_cents + freight_cents
    return "uplift_heavy" if landed_cents > value_cents * Decimal("1.25") else "uplift_standard", {
        "duty_cents": duty_cents,
        "landed_cents": landed_cents,
        "uplift_pct": v.quantize(Decimal(landed_cents - value_cents) * 100 / value_cents),
    }


@C("distance_km speed_kmh handling_hours")
def transit_time_estimate(values: Values) -> CalcResult:
    """Transit days from distance, speed and handling time.

    Driving or sailing time plus port handling is the lead time
    the ship date must absorb; stated in days it feeds the TNA
    rather than a carrier brochure.
    """
    distance_km = values.positive("distance_km")
    speed_kmh = values.positive("speed_kmh")
    handling_hours = values.positive("handling_hours")
    transit_hours = distance_km / speed_kmh + handling_hours
    return "transit_long" if transit_hours > 24 * 30 else "transit_standard", {
        "transit_hours": v.quantize(transit_hours),
        "transit_days": v.quantize(transit_hours / 24),
        "handling_share_pct": v.quantize(handling_hours * 100 / transit_hours),
    }


@C("kg volume_m3 divisor")
def volumetric_weight_check(values: Values) -> CalcResult:
    """Volumetric weight against actual weight at a stated divisor.

    Carriers charge the greater of actual and volumetric weight;
    chargeable weight and the volumetric share state whether
    carton cube or garment mass sets the freight bill.
    """
    actual_kg = values.positive("kg")
    volume_m3 = values.positive("volume_m3")
    divisor = values.positive("divisor")
    volumetric_kg = volume_m3 * 1_000_000 / divisor
    chargeable = max(actual_kg, volumetric_kg)
    return "volumetric_charged" if volumetric_kg > actual_kg else "actual_charged", {
        "volumetric_kg": v.quantize(volumetric_kg),
        "chargeable_kg": v.quantize(chargeable),
        "density_kg_m3": v.quantize(actual_kg / volume_m3),
    }


@C("shipments:i on_time:i late_days")
def carrier_reliability_score(values: Values) -> CalcResult:
    """Carrier on-time share with average late days when late.

    On-time share alone hides how late the late shipments were;
    both figures together rank carriers for the next booking
    round instead of the cheapest quote winning by default.
    """
    shipment_count = values.positive_int("shipments")
    on_time_count = values.positive_int("on_time")
    late_days = values.positive("late_days")
    if on_time_count > shipment_count:
        raise out_of_range("on_time cannot exceed shipments", field="on_time")
    on_time_share = Decimal(on_time_count) / shipment_count
    return "carrier_unreliable" if on_time_share < Decimal("0.85") else "carrier_reliable", {
        "on_time_pct": v.quantize(on_time_share * 100),
        "late_shipments": shipment_count - on_time_count,
        "avg_late_days": v.quantize(late_days),
    }


@C("cartons:i damage_bp:bp carton_value:m")
def transit_damage_cost(values: Values) -> CalcResult:
    """Expected transit damage cost at a stated damage rate.

    Damage rate times cartons times carton value is the expected
    loss the insurance and packaging decisions are priced
    against, per shipment rather than per claim.
    """
    carton_count = values.positive_int("cartons")
    damage_share = values.bp_frac("damage_bp")
    carton_value = values.positive_int("carton_value")
    damaged = Decimal(carton_count) * damage_share
    expected_cents = ceil(damaged * carton_value)
    return "damage_material" if damage_share > Decimal("0.01") else "damage_minor", {
        "expected_damaged_cartons": v.quantize(damaged),
        "expected_cost_cents": expected_cents,
        "cost_per_carton_cents": v.quantize(Decimal(expected_cents) / carton_count),
    }


FREIGHT_MODEL_CALCS: tuple[Calc, ...] = C.calcs
