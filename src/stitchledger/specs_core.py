"""Core entity declarations: actors, buyers, styles, orders, materials."""

from __future__ import annotations

from stitchledger.spec_types import ROLES, Entity, Field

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
    Entity(
        "actor",
        "actors",
        (
            Field.code(),
            Field.text("name"),
            Field.choice("role", ROLES, "operator"),
            Field.choice("status", ("active", "suspended"), "active"),
        ),
        transitions={"active": ("suspended",), "suspended": ("active",)},
        create_permission="admin",
    ),
    Entity(
        "buyer",
        "buyers",
        (
            Field.code(),
            Field.text("name"),
            Field.text("country", required=False, default=""),
            Field.choice("currency", ("USD", "EUR", "GBP"), "USD"),
            Field("contact_email", "email", required=False, default=""),
            Field.positive("payment_terms_days", required=False, default=30),
            Field.choice("status", ("active", "on_hold", "closed"), "active"),
        ),
        transitions={
            "active": ("on_hold", "closed"),
            "on_hold": ("active", "closed"),
            "closed": (),
        },
    ),
    Entity(
        "style",
        "styles",
        (
            Field.code(),
            Field.text("name"),
            Field.choice("category", CATEGORIES, "knit_top"),
            Field.decimal("smv_minutes", high="600"),
            Field.cents("target_cost_cents", required=False, default="0"),
            Field.choice(
                "status",
                ("development", "sampling", "approved", "production", "discontinued"),
                "development",
            ),
        ),
        transitions={
            "development": ("sampling", "discontinued"),
            "sampling": ("approved", "development", "discontinued"),
            "approved": ("production", "discontinued"),
            "production": ("discontinued",),
            "discontinued": (),
        },
    ),
    Entity(
        "purchase-order",
        "purchase_orders",
        (
            Field.code(),
            Field.ref_to("buyer_id", "buyers"),
            Field.ref_to("style_id", "styles"),
            Field.positive("quantity"),
            Field.cents("unit_price_cents"),
            Field.day("order_date"),
            Field.day("ship_date"),
            Field.bp("penalty_bp_per_week"),
            Field.choice(
                "status",
                ("confirmed", "in_production", "shipped", "closed", "cancelled"),
                "confirmed",
            ),
        ),
        transitions={
            "confirmed": ("in_production", "cancelled"),
            "in_production": ("shipped", "cancelled"),
            "shipped": ("closed",),
            "closed": (),
            "cancelled": (),
        },
    ),
    Entity(
        "po-line",
        "po_lines",
        (
            Field.ref_to("po_id", "purchase_orders"),
            Field.text("colour"),
            Field.text("size"),
            Field.positive("quantity"),
        ),
        status_field="",
        has_created_at=False,
    ),
    Entity(
        "bom-line",
        "bom_lines",
        (
            Field.ref_to("style_id", "styles"),
            Field.choice("item_kind", ITEM_KINDS, "fabric"),
            Field.text("item_code"),
            Field.text("description", required=False, default=""),
            Field.decimal("consumption", high="1000"),
            Field.choice("unit", ("metre", "piece", "kilogram", "cone", "set"), "metre"),
            Field.bp("wastage_bp"),
            Field.cents("unit_cost_cents", required=False, default="0"),
        ),
        status_field="",
        has_created_at=False,
    ),
    Entity(
        "operation",
        "operations",
        (
            Field.ref_to("style_id", "styles"),
            Field.positive("seq"),
            Field.text("name"),
            Field.choice("machine", MACHINES, "single_needle"),
            Field.decimal("smv_minutes", high="120"),
            Field.choice("grade", GRADES, "B"),
        ),
        status_field="",
        has_created_at=False,
    ),
    Entity(
        "fabric-roll",
        "fabric_rolls",
        (
            Field.code(),
            Field.text("fabric_code"),
            Field.text("colour"),
            Field.text("shade_lot", required=False, default=""),
            Field.positive("width_cm"),
            Field.positive("gsm"),
            Field.decimal("length_m", high="100000"),
            Field.decimal("inspected_m", required=False, default="0", high="100000"),
            Field.nonnegative("points"),
            Field.text("supplier", required=False, default=""),
            Field.day("received_date", required=False, default=""),
            Field.choice(
                "status",
                ("received", "inspected", "reserved", "issued", "exhausted", "rejected"),
                "received",
            ),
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
    ),
    Entity(
        "trim-stock",
        "trim_stock",
        (
            Field.code(),
            Field.text("item_code"),
            Field.text("description", required=False, default=""),
            Field.nonnegative("quantity"),
            Field.choice("unit", ("piece", "cone", "kilogram", "metre", "set"), "piece"),
            Field.cents("unit_cost_cents", required=False, default="0"),
            Field.choice("status", ("available", "low", "exhausted"), "available"),
        ),
        transitions={
            "available": ("low", "exhausted"),
            "low": ("available", "exhausted"),
            "exhausted": ("available",),
        },
        create_permission="fabric",
    ),
    Entity(
        "reservation",
        "reservations",
        (
            Field.code(),
            Field.ref_to("po_id", "purchase_orders"),
            Field.ref_to("roll_id", "fabric_rolls"),
            Field.decimal("metres", high="100000"),
            Field.choice("status", ("held", "issued", "released", "expired"), "held"),
            Field.text("created_by", required=False, default=""),
        ),
        transitions={
            "held": ("issued", "released", "expired"),
            "issued": (),
            "released": (),
            "expired": (),
        },
        create_permission="fabric",
    ),
)
