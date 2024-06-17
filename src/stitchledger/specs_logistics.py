"""Logistics entity declarations: bookings, quotes, labels, washing."""

from __future__ import annotations

from stitchledger.spec_types import Entity, Field

E = Entity
F = Field

METHODS = ("sea", "air", "road", "rail")
CONTAINERS = ("20ft", "40ft", "40hq", "lcl", "air")

LOGISTICS_ENTITIES: tuple[Entity, ...] = (
    E(
        "shipment-booking",
        "shipment_bookings",
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.text("carrier"),
            F.choice("method", METHODS, "sea"),
            F.text("vessel", required=False, default=""),
            F.day("etd"),
            F.day("eta"),
            F.day("cutoff_date"),
            F.choice("container_type", CONTAINERS, "40hq"),
            F.status("booked", "confirmed", "loaded", "sailed", "arrived", "cancelled"),
        ),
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
        (
            F.code(),
            F.text("carrier"),
            F.choice("method", METHODS, "sea"),
            F.text("origin"),
            F.text("destination"),
            F.cents("rate_cents_per_cbm"),
            F.positive("transit_days"),
            F.day("valid_until"),
            F.status("active", "expired", "withdrawn"),
        ),
        transitions={"active": ("expired", "withdrawn"), "expired": (), "withdrawn": ()},
        create_permission="finance",
    ),
    E(
        "label-batch",
        "label_batches",
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.choice("kind", ("carton", "piece", "hangtag", "poly_bag"), "carton"),
            F.text("prefix"),
            F.positive("start_serial"),
            F.positive("label_count"),
            F.text("void_reason", required=False, default=""),
            F.status("issued", "printed", "applied", "void"),
        ),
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
        (
            F.code(),
            F.ref_to("style_id", "styles"),
            F.text("colour"),
            F.text("size"),
            F.text("upc", required=False, default=""),
            F.status("active", "retired"),
        ),
        transitions={"active": ("retired",), "retired": ()},
        # The stored UPC always carries a verified GS1 check digit,
        # computed by the registration command from the supplied body.
        guarded_fields=("upc",),
    ),
    E(
        "wash-recipe",
        "wash_recipes",
        (
            F.code(),
            F.text("name"),
            F.choice(
                "process", ("enzyme", "stone", "bleach", "softener", "silicone", "rinse"), "enzyme"
            ),
            F.decimal("liquor_ratio", low="1", high="50"),
            F.integer("temp_c"),
            F.positive("cycle_minutes"),
            F.text("chemical_name"),
            F.decimal("dose_g_per_litre", low="0", high="500"),
            F.bp("target_shrinkage_bp", default=300),
            F.status("active", "retired"),
        ),
        transitions={"active": ("retired",), "retired": ()},
        create_permission="production",
    ),
    E(
        "wash-batch",
        "wash_batches",
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.ref_to("recipe_id", "wash_recipes"),
            F.positive("quantity"),
            F.decimal("garment_weight_kg", low="0.01", high="100000"),
            F.bp("shrinkage_bp", default=0),
            F.text("result", required=False, default=""),
            F.text("completed_date", required=False, default=""),
            F.status("planned", "running", "done", "failed"),
        ),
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
)
