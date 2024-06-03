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
)
