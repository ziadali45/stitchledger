"""Warehouse arithmetic: racking, picking, putaway and shrinkage.

Fabric and carton warehouses lose money in travel, mispicks and
shrinkage. These calculators state bay capacity, picking
accuracy, putaway cycle, shrinkage rate, dock-to-stock time and
labour productivity so the store is run on measured throughput.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped
from stitchledger.errors import out_of_range

C = grouped("planning")


@C("picks:i errors:i")
def picking_accuracy_rate(values: Values) -> CalcResult:
    """Picking accuracy share and errors per thousand picks.

    Mispicks become wrong cartons and buyer claims; accuracy
    with errors per thousand states warehouse quality on the
    scale supervisors can act on.
    """
    pick_count = values.positive_int("picks")
    error_count = values.positive_int("errors")
    if error_count > pick_count:
        raise out_of_range("errors cannot exceed picks", field="errors")
    accuracy = Decimal(pick_count - error_count) / pick_count
    return "picking_sloppy" if accuracy < Decimal("0.995") else "picking_held", {
        "accuracy_pct": v.quantize(accuracy * 100, "0.0001"),
        "errors_per_thousand": v.quantize(Decimal(error_count) * 1000 / pick_count),
        "errors": error_count,
    }


C.models(
    "racking-bay-capacity|bays:i levels:i pallets_per_level:i|bay_count:positive_int:bays,"
    "level_count:positive_int:levels,per_level:positive_int:pallets_per_level|"
    "positions=bay_count * level_count * per_level|capacity_large capacity_standard positions "
    "> 1000|pallet_positions=positions;positions_per_bay=level_count * per_level;"
    "bays=bay_count|Pallet positions from bays, levels and pallets per level.~Racking capacity "
    "is positions, not floor area, stated with utilisation against a pallet count it decides "
    "whether the next fabric delivery fits or rents overflow space.",
    "putaway-cycle-time|pallets:i forklifts:i minutes_per_pallet|"
    "pallet_count:positive_int:pallets,forklift_count:positive_int:forklifts,"
    "minutes_each:positive:minutes_per_pallet|elapsed_minutes=Decimal(pallet_count) * "
    "minutes_each / forklift_count|putaway_slow putaway_held elapsed_minutes > 240|"
    "elapsed_minutes=v.quantize(elapsed_minutes);elapsed_hours=v.quantize(elapsed_minutes / "
    "60);pallets_per_forklift_hour=v.quantize(Decimal(60) / minutes_each)|Putaway elapsed time "
    "for pallets across the forklift fleet.~Pallets times minutes each over forklifts is dock "
    "clearing time, against a shift it states whether receiving or putaway is the warehouse "
    "bottleneck.",
    "inventory-shrinkage-rate|book_value:m counted_value:m|book_cents:positive_int:book_value,"
    "counted_cents:positive_int:counted_value|shrinkage_cents=book_cents - counted_cents;"
    "shrinkage_share=Decimal(shrinkage_cents) / book_cents|shrinkage_heavy shrinkage_light "
    "shrinkage_share > Decimal('0.01')|shrinkage_cents=shrinkage_cents;"
    "shrinkage_pct=v.quantize(shrinkage_share * 100, '0.0001');counted_cents=counted_cents|"
    "Inventory shrinkage value and rate against book stock.~Counted against book is shrinkage "
    "from damage, mispicks and theft, rate against book value states whether cycle counting or "
    "security is the answer.",
    "dock-to-stock-time|receipt_hours putaway_hours qc_hours|"
    "receipt_hours:positive:receipt_hours,putaway_hours:positive:putaway_hours,"
    "qc_hours:positive:qc_hours|total_hours=receipt_hours + putaway_hours + qc_hours|dock_slow "
    "dock_held total_hours > 48|total_hours=v.quantize(total_hours);"
    "total_days=v.quantize(total_hours / 24);qc_share_pct=v.quantize(qc_hours * 100 / "
    "total_hours)|Dock-to-stock elapsed time across receipt, QC and putaway.~Fabric "
    "unavailable while it waits is lead time the cutting room feels, total hours with the "
    "largest stage named by share states where the queue actually sits.",
    "warehouse-labour-productivity|cartons:i labour_hours workers:i|"
    "carton_count:positive_int:cartons,labour_hours:positive:labour_hours,"
    "worker_count:positive_int:workers|per_hour=Decimal(carton_count) / labour_hours|"
    "productivity_low productivity_held per_hour < 20|"
    "cartons_per_labour_hour=v.quantize(per_hour);"
    "cartons_per_worker=v.quantize(Decimal(carton_count) / worker_count);"
    "minutes_per_carton=v.quantize(labour_hours * 60 / carton_count, '0.0001')|Cartons handled "
    "per labour hour and per worker shift.~Throughput per labour hour compares shifts and "
    "sites, cartons per worker states the crew size a shipment wave actually needs before "
    "overtime is booked.",
    "aisle-space-share|aisle_m bay_m bays:i|aisle_m:positive:aisle_m,bay_m:positive:bay_m,"
    "bay_count:positive_int:bays|module_m=aisle_m + bay_m|aisles_wide aisles_standard aisle_m "
    "/ module_m > Decimal('0.5')|aisle_share_pct=v.quantize(aisle_m * 100 / module_m);"
    "module_m=v.quantize(module_m);total_width_m=v.quantize(module_m * bay_count)|Aisle share "
    "of warehouse footprint from bay and aisle widths.~Aisles are access bought with storage "
    "space, share of footprint states whether layout or racking height is the capacity lever "
    "left.",
    "order-picking-labour|orders:i lines_per_order pick_minutes_per_line|"
    "order_count:positive_int:orders,lines_each:positive:lines_per_order,"
    "minutes_each:positive:pick_minutes_per_line|total_minutes=Decimal(order_count) * "
    "lines_each * minutes_each|wave_heavy wave_standard total_minutes > 480|"
    "labour_minutes=v.quantize(total_minutes);labour_hours=v.quantize(total_minutes / 60);"
    "minutes_per_order=v.quantize(lines_each * minutes_each)|Picking labour hours for an order "
    "wave at stated line rate.~Orders times lines times minutes is the labour a wave consumes, "
    "hours against shift length states crew size before the wave is released to the floor.",
    "floor-stack-load|pallets:i stack_height_m floor_load_kg_m2 pallet_kg|"
    "pallet_count:positive_int:pallets,stack_height:positive:stack_height_m,"
    "floor_rating:positive:floor_load_kg_m2,pallet_kg:positive:pallet_kg|load_per_m2=pallet_kg "
    "/ Decimal('1.44')|floor_overloaded floor_held load_per_m2 > floor_rating|"
    "load_kg_m2=v.quantize(load_per_m2);rating_kg_m2=v.quantize(floor_rating);"
    "stack_mass_kg=v.quantize(pallet_kg * pallet_count);"
    "stack_height_m=v.quantize(stack_height)|Floor load from stacked pallets against the floor "
    "rating.~Pallet mass over footprint is floor pressure, against the rating it states "
    "whether block stacking is safe or racking must carry the weight instead.",
    "returns-inspection-capacity|returns:i inspection_minutes staff:i|"
    "return_count:positive_int:returns,minutes_each:positive:inspection_minutes,"
    "staff_count:positive_int:staff|elapsed_minutes=Decimal(return_count) * minutes_each / "
    "staff_count|returns_backlog returns_cleared elapsed_minutes > 480|"
    "elapsed_minutes=v.quantize(elapsed_minutes);elapsed_hours=v.quantize(elapsed_minutes / "
    "60);returns_per_staff_hour=v.quantize(Decimal(60) / minutes_each)|Returns inspection "
    "hours and staff load for a stated volume.~Returns times inspection minutes over staff is "
    "elapsed processing time, against a shift it states whether returns clear daily or "
    "accumulate into a second warehouse.",
    "cycle-count-coverage|skus:i counts_per_day:i|sku_count:positive_int:skus,"
    "counts_daily:positive_int:counts_per_day|cycle_days=Decimal(sku_count) / counts_daily|"
    "count_cycle_long count_cycle_held cycle_days > 90|cycle_days=v.quantize(cycle_days);"
    "counts_per_week=counts_daily * 7;skus=sku_count|Cycle-count coverage days to count every "
    "SKU once.~SKUs over counts per day is the count cycle length, a cycle longer than a "
    "quarter means shrinkage hides for months between counts, which the verdict names.",
    "warehouse-energy-cost|energy_kwh area_m2 rate_per_kwh:m|energy_kwh:positive:energy_kwh,"
    "area_m2:positive:area_m2,rate_cents:positive_int:rate_per_kwh|total_cents=ceil(energy_kwh "
    "* rate_cents)|energy_dear energy_standard total_cents / area_m2 > 50|"
    "total_cents=total_cents;cents_per_m2=v.quantize(Decimal(total_cents) / area_m2);"
    "kwh_per_m2=v.quantize(energy_kwh / area_m2, '0.0001')|Warehouse energy cost per square "
    "metre at a stated rate.~Energy over floor area is the occupancy cost nobody budgets, per "
    "square metre it compares lighting and HVAC choices across sites on one figure.",
)

WAREHOUSE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
