"""Operations entity declarations: cutting, sewing, quality, shipment."""

from __future__ import annotations

from stitchledger.spec_types import Entity, Field
from stitchledger.specs_core import GRADES

STAGES = ("cut", "sewing", "finishing", "packing", "shipped")
INSPECTION_KINDS = ("inline", "endline", "final", "fabric", "pre_shipment")
DEFECT_CATEGORIES = (
    "stitching",
    "fabric",
    "measurement",
    "appearance",
    "trim",
    "labelling",
    "packing",
)
SEVERITIES = ("critical", "major", "minor")
SHIP_METHODS = ("sea", "air", "road", "rail", "courier")
CERT_KINDS = ("social_audit", "quality_system", "organic", "recycled", "chemical", "fire_safety")
FINDING_CATEGORIES = ("labour", "safety", "environment", "quality", "documentation", "chemical")

OPS_ENTITIES: tuple[Entity, ...] = (
    Entity(
        "cut-plan",
        "cut_plans",
        (
            Field.code(),
            Field.ref_to("po_id", "purchase_orders"),
            Field.decimal("marker_length_m", high="100"),
            Field.positive("plies"),
            Field.bp("efficiency_bp"),
            Field.positive("planned_qty"),
            Field.choice("status", ("planned", "cutting", "cut", "cancelled"), "planned"),
        ),
        transitions={
            "planned": ("cutting", "cancelled"),
            "cutting": ("cut", "cancelled"),
            "cut": (),
            "cancelled": (),
        },
        create_permission="production",
    ),
    Entity(
        "bundle",
        "bundles",
        (
            Field.code(),
            Field.ref_to("cut_plan_id", "cut_plans"),
            Field.text("colour"),
            Field.text("size"),
            Field.positive("quantity"),
            Field.choice("stage", STAGES, "cut"),
            Field.choice("status", ("open", "complete", "rework", "shipped", "short"), "open"),
        ),
        transitions={
            "open": ("complete", "rework", "short"),
            "rework": ("open", "complete", "short"),
            "complete": ("shipped",),
            "short": (),
            "shipped": (),
        },
        create_permission="production",
    ),
    Entity(
        "sewing-line",
        "sewing_lines",
        (
            Field.code(),
            Field.text("name"),
            Field.positive("operators"),
            Field.positive("shift_minutes", required=False, default=480),
            Field.choice("status", ("active", "idle", "maintenance"), "active"),
        ),
        transitions={
            "active": ("idle", "maintenance"),
            "idle": ("active", "maintenance"),
            "maintenance": ("active", "idle"),
        },
        create_permission="production",
    ),
    Entity(
        "line-operator",
        "line_operators",
        (
            Field.ref_to("line_id", "sewing_lines"),
            Field.text("operator_code"),
            Field.text("name"),
            Field.choice("skill_grade", GRADES, "B"),
            Field.bp("efficiency_bp", default=7000),
            Field.choice("status", ("active", "absent", "left"), "active"),
        ),
        transitions={"active": ("absent", "left"), "absent": ("active", "left"), "left": ()},
        has_created_at=False,
        create_permission="production",
    ),
    Entity(
        "production-entry",
        "production_entries",
        (
            Field.ref_to("line_id", "sewing_lines"),
            Field.ref_to("po_id", "purchase_orders"),
            Field.day("entry_date"),
            Field.integer("hour"),
            Field.nonnegative("produced"),
            Field.nonnegative("defects"),
            Field.nonnegative("operators_present"),
        ),
        status_field="",
        has_created_at=False,
        create_permission="production",
    ),
    Entity(
        "inspection",
        "inspections",
        (
            Field.code(),
            Field.ref_to("po_id", "purchase_orders"),
            Field.choice("kind", INSPECTION_KINDS, "endline"),
            Field.positive("lot_size"),
            Field.positive("sample_size"),
            Field.nonnegative("accept_no"),
            Field.positive("reject_no"),
            Field.nonnegative("defects_found"),
            Field.choice("result", ("pending", "accept", "reject"), "pending"),
            Field.text("inspector", required=False, default=""),
            Field.day("inspected_date", required=False, default=""),
            Field.choice("status", ("open", "closed"), "open"),
        ),
        transitions={"open": ("closed",), "closed": ()},
        create_permission="quality",
    ),
    Entity(
        "defect-record",
        "defect_records",
        (
            Field.ref_to("inspection_id", "inspections"),
            Field.text("defect_code"),
            Field.choice("category", DEFECT_CATEGORIES, "stitching"),
            Field.positive("count"),
            Field.choice("severity", SEVERITIES, "major"),
        ),
        status_field="",
        has_created_at=False,
        create_permission="quality",
    ),
    Entity(
        "rework-order",
        "rework_orders",
        (
            Field.code(),
            Field.ref_to("bundle_id", "bundles"),
            Field.text("defect_code"),
            Field.positive("quantity"),
            Field.choice("status", ("open", "in_progress", "done", "scrapped"), "open"),
            Field.day("opened_date"),
            Field.day("closed_date", required=False, default=""),
        ),
        transitions={
            "open": ("in_progress", "scrapped"),
            "in_progress": ("done", "scrapped"),
            "done": (),
            "scrapped": (),
        },
        create_permission="quality",
    ),
    Entity(
        "carton",
        "cartons",
        (
            Field.code(),
            Field.ref_to("po_id", "purchase_orders"),
            Field.text("colour"),
            Field.text("size_mix"),
            Field.positive("quantity"),
            Field.decimal("gross_weight_kg", required=False, default="0", high="1000"),
            Field.choice("status", ("packed", "labelled", "shipped", "held"), "packed"),
        ),
        transitions={
            "packed": ("labelled", "held"),
            "labelled": ("shipped", "held"),
            "held": ("packed", "labelled"),
            "shipped": (),
        },
        create_permission="production",
    ),
    Entity(
        "shipment",
        "shipments",
        (
            Field.code(),
            Field.ref_to("po_id", "purchase_orders"),
            Field.day("ship_date"),
            Field.choice("method", SHIP_METHODS, "sea"),
            Field.positive("quantity"),
            Field.text("tracking_ref", required=False, default=""),
            Field.choice(
                "status", ("booked", "loaded", "in_transit", "delivered", "cancelled"), "booked"
            ),
        ),
        transitions={
            "booked": ("loaded", "cancelled"),
            "loaded": ("in_transit",),
            "in_transit": ("delivered",),
            "delivered": (),
            "cancelled": (),
        },
    ),
    Entity(
        "invoice",
        "invoices",
        (
            Field.code(),
            Field.ref_to("buyer_id", "buyers"),
            Field.ref_to("po_id", "purchase_orders"),
            Field.cents("amount_cents"),
            Field.day("issued_date"),
            Field.day("due_date"),
            Field.cents("paid_cents", required=False, default="0"),
            Field.choice("status", ("issued", "part_paid", "paid", "overdue", "void"), "issued"),
        ),
        transitions={
            "issued": ("part_paid", "paid", "overdue", "void"),
            "part_paid": ("paid", "overdue"),
            "overdue": ("part_paid", "paid"),
            "paid": (),
            "void": (),
        },
        create_permission="finance",
    ),
    Entity(
        "certificate",
        "certificates",
        (
            Field.code(),
            Field.choice("kind", CERT_KINDS, "social_audit"),
            Field.text("issuer"),
            Field.text("scope", required=False, default=""),
            Field.day("issued_date"),
            Field.day("expiry_date"),
            Field.choice("status", ("valid", "expiring", "expired", "revoked"), "valid"),
        ),
        transitions={
            "valid": ("expiring", "expired", "revoked"),
            "expiring": ("valid", "expired", "revoked"),
            "expired": ("valid",),
            "revoked": (),
        },
        create_permission="quality",
    ),
    Entity(
        "tna-task",
        "tna_tasks",
        (
            Field.ref_to("po_id", "purchase_orders"),
            Field.text("name"),
            Field.text("owner", required=False, default=""),
            Field.day("planned_date"),
            Field.day("done_date", required=False, default=""),
            Field.choice("status", ("pending", "done", "blocked", "waived"), "pending"),
        ),
        transitions={
            "pending": ("done", "blocked", "waived"),
            "blocked": ("pending", "done", "waived"),
            "done": (),
            "waived": (),
        },
        has_created_at=False,
    ),
    Entity(
        "audit-finding",
        "audit_findings",
        (
            Field.code(),
            Field.ref_to("buyer_id", "buyers", required=False),
            Field.choice("category", FINDING_CATEGORIES, "quality"),
            Field.choice("severity", SEVERITIES, "minor"),
            Field.text("description"),
            Field.day("due_date"),
            Field.choice("status", ("open", "corrective_action", "verified", "closed"), "open"),
        ),
        transitions={
            "open": ("corrective_action",),
            "corrective_action": ("verified", "open"),
            "verified": ("closed",),
            "closed": (),
        },
        create_permission="quality",
    ),
)
