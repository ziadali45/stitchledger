"""Logistics entity declarations: bookings, quotes, labels, washing."""

from __future__ import annotations

from stitchledger.spec_types import Entity

E = Entity


LOGISTICS_ENTITIES: tuple[Entity, ...] = (
    E(
        "shipment-booking",
        "shipment_bookings",
        "code po_id:ref=purchase_orders carrier method:choice=sea/air/road/rail@sea vessel? "
        "etd:date eta:date cutoff_date:date container_type:choice=20ft/40ft/40hq/lcl/air@40hq "
        "status:status=booked/confirmed/loaded/sailed/arrived/cancelled",
        transitions={
            "booked": ("confirmed", "cancelled"),
            "confirmed": ("loaded", "cancelled"),
            "loaded": ("sailed",),
            "sailed": ("arrived",),
            "arrived": (),
            "cancelled": (),
        },
        # Loading is owned by the scheduling domain command: it checks the
        # final-audit release and packed cartons before goods move.
        guarded_transitions=("loaded", "sailed", "arrived"),
    ),
    E(
        "freight-quote",
        "freight_quotes",
        "code carrier method:choice=sea/air/road/rail@sea origin destination "
        "rate_cents_per_cbm:cents transit_days:pos valid_until:date "
        "status:status=active/expired/withdrawn",
        transitions={"active": ("expired", "withdrawn"), "expired": (), "withdrawn": ()},
        create_permission="finance",
    ),
    E(
        "label-batch",
        "label_batches",
        "code po_id:ref=purchase_orders kind:choice=carton/piece/hangtag/poly_bag@carton prefix "
        "start_serial:pos label_count:pos void_reason? status:status=issued/printed/applied/void",
        transitions={
            "issued": ("printed", "void"),
            "printed": ("applied", "void"),
            "applied": (),
            "void": (),
        },
        create_permission="production",
        # Serial ranges are allocated by the domain command (overlap
        # check); printing and voiding are domain-owned transitions.
        guarded_fields=("void_reason",),
        guarded_transitions=("printed", "void"),
    ),
    E(
        "barcode-assignment",
        "barcode_assignments",
        "code style_id:ref=styles colour size upc? status:status=active/retired",
        transitions={"active": ("retired",), "retired": ()},
        # The stored UPC always carries a verified GS1 check digit,
        # computed by the registration command from the supplied body.
        guarded_fields=("upc",),
    ),
    E(
        "wash-recipe",
        "wash_recipes",
        "code name process:choice=enzyme/stone/bleach/softener/silicone/rinse@enzyme "
        "liquor_ratio:decimal=1..50 temp_c:int cycle_minutes:pos chemical_name "
        "dose_g_per_litre:decimal=0..500 target_shrinkage_bp:bp=300 status:status=active/retired",
        transitions={"active": ("retired",), "retired": ()},
        create_permission="production",
    ),
    E(
        "wash-batch",
        "wash_batches",
        "code po_id:ref=purchase_orders recipe_id:ref=wash_recipes quantity:pos "
        "garment_weight_kg:decimal=0.01..100000 shrinkage_bp:bp=0 result? completed_date? "
        "status:status=planned/running/done/failed",
        transitions={
            "planned": ("running", "failed"),
            "running": ("done", "failed"),
            "done": (),
            "failed": (),
        },
        create_permission="production",
        # Shrinkage verdict is measured at completion, never declared
        # up front; done/failed are domain-owned transitions.
        guarded_fields=("shrinkage_bp", "result", "completed_date"),
        guarded_transitions=("done", "failed"),
    ),
    E(
        "machine",
        "machines",
        "code name kind:choice=sewing/overlock/flatlock/cutting/pressing/boiler "
        "line_id?:ref=sewing_lines installed_date:date "
        "status:status=active/retired",
        transitions={"active": ("retired",), "retired": ()},
        create_permission="production",
    ),
    E(
        "maintenance-job",
        "maintenance_jobs",
        "code machine_id:ref=machines "
        "kind:choice=preventive/breakdown/inspection@breakdown "
        "scheduled_date:date completed_date? downtime_minutes:nonneg=0 "
        "cost_cents:cents=0 notes? "
        "status:status=scheduled/in_progress/done/cancelled",
        transitions={
            "scheduled": ("in_progress", "cancelled"),
            "in_progress": ("done", "cancelled"),
            "done": (),
            "cancelled": (),
        },
        create_permission="production",
        # Completion records downtime and cost through the domain
        # command so MTBF/MTTR arithmetic has one writer.
        guarded_fields=("completed_date", "downtime_minutes", "cost_cents"),
        guarded_transitions=("done",),
    ),
    E(
        "utility-meter",
        "utility_meters",
        "code name kind:choice=electricity/water/gas/diesel unit "
        "rate_cents_per_unit:cents status:status=active/retired",
        transitions={"active": ("retired",), "retired": ()},
        create_permission="production",
    ),
    E(
        "meter-reading",
        "meter_readings",
        "code meter_id:ref=utility_meters reading_date:date "
        "value:decimal=0..100000000 consumption:decimal=0..100000000 "
        "cost_cents:cents=0 status:status=recorded/void",
        transitions={"recorded": ("void",), "void": ()},
        create_permission="production",
        # Consumption and cost are derived from the previous reading,
        # never typed in; a rolled-back meter is refused, not guessed.
        guarded_fields=("consumption", "cost_cents"),
    ),
)
