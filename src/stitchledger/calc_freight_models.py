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


C.models(
    "sea-freight-cbm-cost|cbm rate_per_cbm:m cartons:i|cbm:positive:cbm,"
    "rate_cents:positive_int:rate_per_cbm,carton_count:positive_int:cartons|"
    "total_cents=ceil(cbm * rate_cents)|freight_heavy freight_standard total_cents > 500000|"
    "total_cents=total_cents;cents_per_carton=v.quantize(Decimal(total_cents) / carton_count);"
    "cbm_per_carton=v.quantize(cbm / carton_count, '0.0001')|Sea freight cost from chargeable "
    "volume, per carton.~Ocean freight is bought by cubic metre, total cost and cost per "
    "carton state what consolidation saves when cartons cube out before they weigh out.",
    "air-freight-premium|kg air_rate_per_kg:m sea_rate_per_kg:m|weight_kg:positive:kg,"
    "air_rate:positive_int:air_rate_per_kg,sea_rate:positive_int:sea_rate_per_kg|"
    "air_cents=ceil(weight_kg * air_rate);sea_cents=ceil(weight_kg * sea_rate)|premium_steep "
    "premium_moderate air_cents > sea_cents * 5|air_cents=air_cents;sea_cents=sea_cents;"
    "premium_cents=air_cents - sea_cents;multiple=v.quantize(Decimal(air_cents) / sea_cents) "
    "if sea_cents else None|Air freight premium over sea for the same chargeable "
    "weight.~Flying a late order buys weeks at a multiple of sea cost, the premium in cents "
    "and as a multiple is the number weighed against the late-delivery penalty it avoids.",
    "container-turnaround|containers:i cycle_days trips_per_month:i|"
    "container_count:positive_int:containers,cycle_days:positive:cycle_days,"
    "trip_count:positive_int:trips_per_month|required=ceil(Decimal(trip_count) * cycle_days / "
    "30)|fleet_short fleet_held container_count < required|required_containers=required;"
    "provided_containers=container_count;utilisation_pct=v.quantize(Decimal(required) * 100 / "
    "container_count)|Container fleet needed for a monthly trip rate at cycle time.~Trips "
    "times cycle days over the month is the fleet the schedule consumes, required containers "
    "against the stated fleet names the shortfall before bookings fail.",
    "port-storage-cost|containers:i free_days:i storage_days:i rate_per_day:m|"
    "container_count:positive_int:containers,free_days:positive_int:free_days,"
    "storage_days:positive_int:storage_days,rate_cents:positive_int:rate_per_day|"
    "chargeable_days=max(storage_days - free_days, 0);total_cents=chargeable_days * rate_cents "
    "* container_count|storage_charged storage_free chargeable_days|"
    "chargeable_days=chargeable_days;total_cents=total_cents;"
    "cents_per_container=chargeable_days * rate_cents|Port storage cost after free days, per "
    "container and total.~Storage charges start when free time ends, chargeable days times the "
    "daily rate is the cost of a slow clearance, stated before the invoice arrives.",
    "cross-dock-throughput|cartons:i dock_doors:i hours|carton_count:positive_int:cartons,"
    "door_count:positive_int:dock_doors,window_hours:positive:hours|rate=Decimal(carton_count) "
    "/ (door_count * window_hours)|dock_stretched dock_held rate > 120|"
    "cartons_per_door_hour=v.quantize(rate);cartons_per_hour=v.quantize(Decimal(carton_count) "
    "/ window_hours);minutes_per_carton_door=v.quantize(Decimal(60) / rate, '0.0001')|"
    "Cross-dock cartons per door-hour against a stated window.~Cartons through doors in the "
    "available hours is the rate the dock crew must sustain, per door-hour it compares shifts "
    "and sites on one figure.",
    "pallet-capacity-plan|cartons:i cartons_per_pallet:i pallets:i|"
    "carton_count:positive_int:cartons,per_pallet:positive_int:cartons_per_pallet,"
    "pallet_count:positive_int:pallets|required=ceil(Decimal(carton_count) / per_pallet)|"
    "pallets_short pallets_held pallet_count < required|required_pallets=required;"
    "provided_pallets=pallet_count;cartons_on_last_pallet=carton_count - (required - 1) * "
    "per_pallet|Pallets required for a carton count against pallets provided.~Cartons per "
    "pallet is set by footprint and stack height, required pallets against provided states "
    "whether the loading plan fits the pallet pool or rents more.",
    "landed-cost-buildup|value:m duty_bp:bp freight:m|value_cents:positive_int:value,"
    "duty_share:bp_frac:duty_bp,freight_cents:integer:freight|"
    "duty_cents=ceil(Decimal(value_cents) * duty_share);landed_cents=value_cents + duty_cents "
    "+ freight_cents|uplift_heavy uplift_standard landed_cents > value_cents * Decimal('1.25')|"
    "duty_cents=duty_cents;landed_cents=landed_cents;"
    "uplift_pct=v.quantize(Decimal(landed_cents - value_cents) * 100 / value_cents)|Landed "
    "cost from goods value, duty share and freight.~Duty applies to the customs value, freight "
    "adds after duty. Landed total and uplift share state what the buyer-side cost really is "
    "against the invoice price.",
    "transit-time-estimate|distance_km speed_kmh handling_hours|"
    "distance_km:positive:distance_km,speed_kmh:positive:speed_kmh,"
    "handling_hours:positive:handling_hours|transit_hours=distance_km / speed_kmh + "
    "handling_hours|transit_long transit_standard transit_hours > 24 * 30|"
    "transit_hours=v.quantize(transit_hours);transit_days=v.quantize(transit_hours / 24);"
    "handling_share_pct=v.quantize(handling_hours * 100 / transit_hours)|Transit days from "
    "distance, speed and handling time.~Driving or sailing time plus port handling is the lead "
    "time the ship date must absorb, stated in days it feeds the TNA rather than a carrier "
    "brochure.",
    "volumetric-weight-check|kg volume_m3 divisor|actual_kg:positive:kg,"
    "volume_m3:positive:volume_m3,divisor:positive:divisor|volumetric_kg=volume_m3 * 1000000 / "
    "divisor;chargeable=max(actual_kg, volumetric_kg)|volumetric_charged actual_charged "
    "volumetric_kg > actual_kg|volumetric_kg=v.quantize(volumetric_kg);"
    "chargeable_kg=v.quantize(chargeable);density_kg_m3=v.quantize(actual_kg / volume_m3)|"
    "Volumetric weight against actual weight at a stated divisor.~Carriers charge the greater "
    "of actual and volumetric weight, chargeable weight and the volumetric share state whether "
    "carton cube or garment mass sets the freight bill.",
    "transit-damage-cost|cartons:i damage_bp:bp carton_value:m|"
    "carton_count:positive_int:cartons,damage_share:bp_frac:damage_bp,"
    "carton_value:positive_int:carton_value|damaged=Decimal(carton_count) * damage_share;"
    "expected_cents=ceil(damaged * carton_value)|damage_material damage_minor damage_share > "
    "Decimal('0.01')|expected_damaged_cartons=v.quantize(damaged);"
    "expected_cost_cents=expected_cents;"
    "cost_per_carton_cents=v.quantize(Decimal(expected_cents) / carton_count)|Expected transit "
    "damage cost at a stated damage rate.~Damage rate times cartons times carton value is the "
    "expected loss the insurance and packaging decisions are priced against, per shipment "
    "rather than per claim.",
)

FREIGHT_MODEL_CALCS: tuple[Calc, ...] = C.calcs
