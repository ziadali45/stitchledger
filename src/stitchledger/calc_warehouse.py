"""Labels, serials and warehouse space arithmetic."""

from __future__ import annotations

from stitchledger.engine import Calc, grouped

C = grouped("planning")


C.models(
    "label-roll-usage|labels:i labels_per_roll:i waste_bp:bp=200|"
    "labels:positive_int:labels,per_roll:positive_int:labels_per_roll,waste_bp:bp_frac:waste_bp|"
    "!2:out_of_range:waste_bp must be within 0..9999:waste_bp:not 0 <= waste_bp < 1;"
    "usable=floor(Decimal(per_roll) * (1 - waste_bp));"
    "!2:out_of_range:waste leaves no usable labels per roll::usable <= 0;"
    "rolls=ceil(Decimal(labels) / Decimal(usable))|='planned'|usable_per_roll=usable;"
    "rolls=rolls;labels_printed=rolls * per_roll;waste_labels=rolls * per_roll - labels|"
    "Label rolls needed for a print run including setup waste.",
    "serial-capacity|start_serial:i end_serial:i daily_labels:i|"
    "start:positive_int:start_serial,end:positive_int:end_serial,daily:positive_int:daily_labels|"
    "!2:out_of_range:end_serial cannot precede start_serial::end < start;"
    "serial_capacity_value=end - start + 1|"
    "ample register_new_prefix serial_capacity_value >= daily * 30|"
    "capacity=serial_capacity_value;days_of_supply=serial_capacity_value // daily;"
    "remainder_labels=serial_capacity_value % daily|"
    "How long a serial range lasts at a stated daily label volume.",
    "hangtag-cost|"
    "quantity:i ticket_cents:i sticker_cents:i pin_cents:i labour_cents_per_garment:i|"
    "hangtag_cost_quantity:positive_int:quantity,ticket:integer+dec:ticket_cents,"
    "sticker:integer+dec:sticker_cents,pin:integer+dec:pin_cents,"
    "labour:integer+dec:labour_cents_per_garment|"
    "!2:out_of_range:component costs cannot be negative::min(ticket, sticker, pin, labour) < 0;"
    "per_garment=ticket + sticker + pin + labour|='priced'|"
    "per_garment_cents=ceil(per_garment);"
    "total_cents=ceil(per_garment * hangtag_cost_quantity);"
    "total_usd=v.format_money(ceil(per_garment * hangtag_cost_quantity))|"
    "Hangtag and ticket cost per garment across tag components.",
    "warehouse-space|cartons:i cartons_per_pallet:i stack_levels:i aisle_bp:bp=3000|"
    "cartons:positive_int:cartons,per_pallet:positive_int:cartons_per_pallet,"
    "stack_levels:positive_int:stack_levels,aisle_bp:bp_frac:aisle_bp|"
    "!2:out_of_range:aisle_bp must be within 0..9999::not 0 <= aisle_bp < 1;"
    "pallets=ceil(Decimal(cartons) / per_pallet);"
    "positions=ceil(Decimal(pallets) / stack_levels);"
    "gross_positions=ceil(Decimal(positions) / (1 - aisle_bp))|='planned'|pallets=pallets;"
    "floor_positions=positions;gross_positions_with_aisles=gross_positions|"
    "Warehouse pallet positions for carton stock at a stacking height.",
    "pallet-pattern|"
    "pallet_length_cm pallet_width_cm carton_length_cm carton_width_cm layers:i|"
    "pallet_l:positive:pallet_length_cm,pallet_w:positive:pallet_width_cm,"
    "carton_l:positive:carton_length_cm,carton_w:positive:carton_width_cm,"
    "layers:positive_int:layers|"
    "straight=floor(pallet_l / carton_l) * floor(pallet_w / carton_w);"
    "rotated=floor(pallet_l / carton_w) * floor(pallet_w / carton_l);"
    "per_layer=max(straight, rotated);"
    "!2:carton_exceeds_pallet:carton does not fit the pallet::per_layer == 0;"
    "utilisation=Decimal(per_layer) * carton_l * carton_w / (pallet_l * pallet_w) * 100|"
    "='planned'|cartons_per_layer=per_layer;"
    "orientation='straight' if straight >= rotated else 'rotated';"
    "cartons_per_pallet=per_layer * layers;"
    "footprint_utilisation_pct=v.quantize(utilisation, '0.01')|"
    "Cartons per pallet layer by footprint, with overhang refused.",
    "print-waste|printed:i misprints:i cost_cents_per_label:i|printed:positive_int:printed,"
    "misprints:integer:misprints,cost_each:integer+dec:cost_cents_per_label|"
    "!2:out_of_range:misprints within printed, cost cannot be negative::misprints < 0 or "
    "misprints > printed or cost_each < 0|within_budget excess_waste misprints * 50 <= printed|"
    "good_labels=printed - misprints;waste_pct=pct(Decimal(misprints), Decimal(printed));"
    "voided_serials=misprints;waste_cents=ceil(Decimal(misprints) * cost_each)|Misprint and "
    "reprint waste against the label budget.~Reprints are not free serials: each reprinted "
    "carton label must void the original, so waste is reported as voided serials as well as "
    "cost.",
    "inventory-turns|annual_cogs_cents:i average_inventory_cents:i target_turns|"
    "annual_cogs:positive_int+dec:annual_cogs_cents,"
    "average_inventory:positive_int+dec:average_inventory_cents,"
    "target_turns:positive:target_turns|turns=annual_cogs / average_inventory;"
    "target_inventory=annual_cogs / target_turns|lean overstocked turns >= target_turns|"
    "turns=v.quantize(turns, '0.01');days_of_stock=v.quantize(Decimal(365) / turns, '0.01');"
    "target_inventory_cents=ceil(target_inventory);excess_cents=ceil(max(average_inventory - "
    "target_inventory, Decimal(0)))|Inventory turns and days of stock from average inventory "
    "value.~Turns translate a stock ledger into time: days of stock is how long cash sits on "
    "shelves before it becomes a garment.",
)

WAREHOUSE_CALCS: tuple[Calc, ...] = C.calcs
