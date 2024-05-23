"""Core entity declarations: actors, buyers, styles, orders, materials."""

from __future__ import annotations

from stitchledger.spec_types import ROLES, Entity, Field

# Declared-row shorthand: E = entity, F = field factory.
E = Entity
F = Field

CATEGORIES = ("knit_top", "woven_top", "bottom", "dress", "outerwear", "underwear", "uniform")
ITEM_KINDS = ("fabric", "trim", "accessory", "packaging", "thread", "label")
MACHINES = (
    "overlock",
    "flatlock",
    "single_needle",
    "double_needle",
    "buttonhole",
    "bartack",
    "manual",
    "press",
)
GRADES = ("A", "B", "C", "D")

CORE_ENTITIES: tuple[Entity, ...] = (
    E(
        "actor",
        "actors",
        (
            F.code(),
            F.text("name"),
            F.choice("role", ROLES, "operator"),
            F.status("active", "suspended"),
        ),
        transitions={"active": ("suspended",), "suspended": ("active",)},
        create_permission="admin",
    ),
    E(
        "buyer",
        "buyers",
        (
            F.code(),
            F.text("name"),
            F.text("country", required=False, default=""),
            F.choice("currency", ("USD", "EUR", "GBP"), "USD"),
            Field("contact_email", "email", required=False, default=""),
            F.positive("payment_terms_days", required=False, default=30),
            F.status("active", "on_hold", "closed"),
        ),
        transitions={
            "active": ("on_hold", "closed"),
            "on_hold": ("active", "closed"),
            "closed": (),
        },
    ),
    E(
        "style",
        "styles",
        (
            F.code(),
            F.text("name"),
            F.choice("category", CATEGORIES, "knit_top"),
            F.decimal("smv_minutes", high="600"),
            F.cents("target_cost_cents", required=False, default="0"),
            F.status("development", "sampling", "approved", "production", "discontinued"),
        ),
        transitions={
            "development": ("sampling", "discontinued"),
            "sampling": ("approved", "development", "discontinued"),
            "approved": ("production", "discontinued"),
            "production": ("discontinued",),
            "discontinued": (),
        },
    ),
    E(
        "purchase-order",
        "purchase_orders",
        (
            F.code(),
            F.ref_to("buyer_id", "buyers"),
            F.ref_to("style_id", "styles"),
            F.positive("quantity"),
            F.cents("unit_price_cents"),
            F.day("order_date"),
            F.day("ship_date"),
            F.bp("penalty_bp_per_week"),
            F.status("confirmed", "in_production", "shipped", "closed", "cancelled"),
        ),
        transitions={
            "confirmed": ("in_production", "cancelled"),
            "in_production": ("shipped", "cancelled"),
            "shipped": ("closed",),
            "closed": (),
            "cancelled": (),
        },
        guarded_transitions=("closed",),
    ),
    E(
        "po-line",
        "po_lines",
        (
            F.ref_to("po_id", "purchase_orders"),
            F.text("colour"),
            F.text("size"),
            F.positive("quantity"),
        ),
        status_field="",
        has_created_at=False,
    ),
    E(
        "bom-line",
        "bom_lines",
        (
            F.ref_to("style_id", "styles"),
            F.choice("item_kind", ITEM_KINDS, "fabric"),
            F.text("item_code"),
            F.text("description", required=False, default=""),
            F.decimal("consumption", high="1000"),
            F.choice("unit", ("metre", "piece", "kilogram", "cone", "set"), "metre"),
            F.bp("wastage_bp"),
            F.cents("unit_cost_cents", required=False, default="0"),
        ),
        status_field="",
        has_created_at=False,
    ),
    E(
        "operation",
        "operations",
        (
            F.ref_to("style_id", "styles"),
            F.positive("seq"),
            F.text("name"),
            F.choice("machine", MACHINES, "single_needle"),
            F.decimal("smv_minutes", high="120"),
            F.choice("grade", GRADES, "B"),
        ),
        status_field="",
        has_created_at=False,
    ),
    E(
        "fabric-roll",
        "fabric_rolls",
        (
            F.code(),
            F.text("fabric_code"),
            F.text("colour"),
            F.text("shade_lot", required=False, default=""),
            F.positive("width_cm"),
            F.positive("gsm"),
            F.decimal("length_m", high="100000"),
            F.decimal("inspected_m", required=False, default="0", high="100000"),
            F.nonnegative("points"),
            F.text("supplier", required=False, default=""),
            F.day("received_date", required=False, default=""),
            F.status("received", "inspected", "reserved", "issued", "exhausted", "rejected"),
        ),
        transitions={
            "received": ("inspected", "rejected"),
            "inspected": ("reserved", "issued", "rejected"),
            "reserved": ("issued", "inspected"),
            "issued": ("exhausted", "inspected"),
            "exhausted": (),
            "rejected": (),
        },
        create_permission="fabric",
        guarded_fields=("inspected_m", "points"),
        guarded_transitions=("inspected", "reserved", "issued", "exhausted"),
    ),
    E(
        "trim-stock",
        "trim_stock",
        (
            F.code(),
            F.text("item_code"),
            F.text("description", required=False, default=""),
            F.nonnegative("quantity"),
            F.choice("unit", ("piece", "cone", "kilogram", "metre", "set"), "piece"),
            F.cents("unit_cost_cents", required=False, default="0"),
            F.status("available", "low", "exhausted"),
        ),
        transitions={
            "available": ("low", "exhausted"),
            "low": ("available", "exhausted"),
            "exhausted": ("available",),
        },
        create_permission="fabric",
    ),
    E(
        "reservation",
        "reservations",
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.ref_to("roll_id", "fabric_rolls"),
            F.decimal("metres", high="100000"),
            F.status("held", "issued", "released", "expired"),
            F.text("created_by", required=False, default=""),
        ),
        transitions={
            "held": ("issued", "released", "expired"),
            "issued": (),
            "released": (),
            "expired": (),
        },
        create_permission="fabric",
        guarded_fields=("po_id", "roll_id", "metres"),
        guarded_transitions=("issued",),
    ),
)
