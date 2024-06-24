"""Core entity declarations: actors, buyers, styles, orders, materials."""

from __future__ import annotations

from stitchledger.spec_types import Entity

# E = entity row; fields are compact spec strings (see spec_types).
E = Entity


CORE_ENTITIES: tuple[Entity, ...] = (
    E(
        "actor",
        "actors",
        "code name "
        "role:choice=admin/manager/merchandiser/storekeeper/supervisor/"
        "inspector/operator/viewer@operator "
        "status:status=active/suspended",
        transitions={"active": ("suspended",), "suspended": ("active",)},
        create_permission="admin",
    ),
    E(
        "buyer",
        "buyers",
        "code name country? currency:choice=USD/EUR/GBP@USD contact_email?:email "
        "payment_terms_days:pos=30 status:status=active/on_hold/closed",
        transitions={
            "active": ("on_hold", "closed"),
            "on_hold": ("active", "closed"),
            "closed": (),
        },
    ),
    E(
        "style",
        "styles",
        "code name "
        "category:choice=knit_top/woven_top/bottom/dress/outerwear/underwear/uniform@knit_top "
        "smv_minutes:decimal=0..600 target_cost_cents:cents=0 "
        "status:status=development/sampling/approved/production/discontinued",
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
        "code buyer_id:ref=buyers style_id:ref=styles quantity:pos unit_price_cents:cents "
        "order_date:date ship_date:date penalty_bp_per_week:bp=0 "
        "status:status=confirmed/in_production/shipped/closed/cancelled",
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
        "po_id:ref=purchase_orders colour size quantity:pos",
        status_field="",
        has_created_at=False,
    ),
    E(
        "bom-line",
        "bom_lines",
        "style_id:ref=styles item_kind:choice=fabric/trim/accessory/packaging/thread/label@fabric "
        "item_code description? consumption:decimal=0..1000 "
        "unit:choice=metre/piece/kilogram/cone/set@metre wastage_bp:bp=0 unit_cost_cents:cents=0",
        status_field="",
        has_created_at=False,
    ),
    E(
        "operation",
        "operations",
        "style_id:ref=styles seq:pos name "
        "machine:choice=overlock/flatlock/single_needle/double_needle/"
        "buttonhole/bartack/manual/press@single_needle "
        "smv_minutes:decimal=0..120 grade:choice=A/B/C/D@B",
        status_field="",
        has_created_at=False,
    ),
    E(
        "fabric-roll",
        "fabric_rolls",
        "code fabric_code colour shade_lot? width_cm:pos gsm:pos length_m:decimal=0..100000 "
        "inspected_m?:decimal=0..100000 points:nonneg=0 supplier? received_date?:date "
        "status:status=received/inspected/reserved/issued/exhausted/rejected",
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
        "code item_code description? quantity:nonneg=0 "
        "unit:choice=piece/cone/kilogram/metre/set@piece unit_cost_cents:cents=0 "
        "status:status=available/low/exhausted",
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
        "code po_id:ref=purchase_orders roll_id:ref=fabric_rolls metres:decimal=0..100000 "
        "status:status=held/issued/released/expired created_by?",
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
