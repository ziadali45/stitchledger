"""Logistics entity declarations: bookings, quotes, labels, washing."""

from __future__ import annotations

from stitchledger.spec_parse import entities
from stitchledger.spec_types import Entity

LOGISTICS_ENTITIES: tuple[Entity, ...] = entities(
    "shipment-booking | code po_id:ref=purchase_orders carrier "
    "method:choice=sea/air/road/rail@sea vessel? etd:date eta:date cutoff_date:date "
    "container_type:choice=20ft/40ft/40hq/lcl/air@40hq "
    "status:status=booked/confirmed/loaded/sailed/arrived/cancelled | "
    "booked>confirmed,cancelled confirmed>loaded,cancelled loaded>sailed sailed>arrived "
    "arrived> cancelled> | guarded_to=loaded,sailed,arrived",
    "freight-quote | code carrier method:choice=sea/air/road/rail@sea origin destination "
    "rate_cents_per_cbm:cents transit_days:pos valid_until:date "
    "status:status=active/expired/withdrawn | active>expired,withdrawn expired> withdrawn> | "
    "create=finance create_validators=freight_route",
    "label-batch | code po_id:ref=purchase_orders "
    "kind:choice=carton/piece/hangtag/poly_bag@carton prefix start_serial:pos label_count:pos "
    "void_reason? status:status=issued/printed/applied/void | issued>printed,void "
    "printed>applied,void applied> void> | create=production guarded=void_reason "
    "guarded_to=printed,void",
    "barcode-assignment | code style_id:ref=styles colour size upc? "
    "status:status=active/retired | active>retired retired> | guarded=upc",
    "wash-recipe | code name process:choice=enzyme/stone/bleach/softener/silicone/rinse@enzyme "
    "liquor_ratio:decimal=1..50 temp_c:int cycle_minutes:pos chemical_name "
    "dose_g_per_litre:decimal=0z..500 target_shrinkage_bp:bp=300 status:status=active/retired | "
    "active>retired retired> | create=production",
    "wash-batch | code po_id:ref=purchase_orders recipe_id:ref=wash_recipes quantity:pos "
    "garment_weight_kg:decimal=0.01..100000 shrinkage_bp:bp=0 result? completed_date?:date "
    "status:status=planned/running/done/failed | planned>running,failed running>done,failed "
    "done> failed> | create=production guarded=shrinkage_bp,result,completed_date "
    "guarded_to=done,failed",
    "machine | code name kind:choice=sewing/overlock/flatlock/cutting/pressing/boiler "
    "line_id?:ref=sewing_lines installed_date:date status:status=active/retired | "
    "active>retired retired> | create=production",
    "maintenance-job | code machine_id:ref=machines "
    "kind:choice=preventive/breakdown/inspection@breakdown scheduled_date:date "
    "completed_date?:date downtime_minutes:nonneg=0 cost_cents:cents=0 notes? "
    "status:status=scheduled/in_progress/done/cancelled | scheduled>in_progress,cancelled "
    "in_progress>done,cancelled done> cancelled> | create=production "
    "guarded=completed_date,downtime_minutes,cost_cents guarded_to=done",
    "utility-meter | code name kind:choice=electricity/water/gas/diesel unit "
    "rate_cents_per_unit:cents status:status=active/retired | active>retired retired> | "
    "create=production",
    "meter-reading | code meter_id:ref=utility_meters reading_date:date "
    "value:decimal=0z..100000000 consumption:decimal=0z..100000000 cost_cents:cents=0 "
    "status:status=recorded/void | recorded>void void> | create=production "
    "guarded=consumption,cost_cents",
)
