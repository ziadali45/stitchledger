"""Operations entity declarations: cutting, sewing, quality, shipment."""

from __future__ import annotations

from stitchledger.spec_types import Entity, Field
from stitchledger.specs_core import GRADES

# Declared-row shorthand: E = entity, F = field factory.
E = Entity
F = Field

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
    E(
        "cut-plan",
        "cut_plans",
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.decimal("marker_length_m", high="100"),
            F.positive("plies"),
            F.bp("efficiency_bp"),
            F.positive("planned_qty"),
            F.status("planned", "cutting", "cut", "cancelled"),
        ),
        transitions={
            "planned": ("cutting", "cancelled"),
            "cutting": ("cut", "cancelled"),
            "cut": (),
            "cancelled": (),
        },
        create_permission="production",
        guarded_transitions=("cutting",),
    ),
    E(
        "bundle",
        "bundles",
        (
            F.code(),
            F.ref_to("cut_plan_id", "cut_plans"),
            F.text("colour"),
            F.text("size"),
            F.positive("quantity"),
            F.choice("stage", STAGES, "cut"),
            F.status("open", "complete", "rework", "shipped", "short"),
        ),
        transitions={
            "open": ("complete", "rework", "short"),
            "rework": ("open", "complete", "short"),
            "complete": ("shipped",),
            "short": (),
            "shipped": (),
        },
        create_permission="production",
        guarded_transitions=("shipped",),
    ),
    E(
        "sewing-line",
        "sewing_lines",
        (
            F.code(),
            F.text("name"),
            F.positive("operators"),
            F.positive("shift_minutes", required=False, default=480),
            F.status("active", "idle", "maintenance"),
        ),
        transitions={
            "active": ("idle", "maintenance"),
            "idle": ("active", "maintenance"),
            "maintenance": ("active", "idle"),
        },
        create_permission="production",
    ),
    E(
        "line-operator",
        "line_operators",
        (
            F.ref_to("line_id", "sewing_lines"),
            F.text("operator_code"),
            F.text("name"),
            F.choice("skill_grade", GRADES, "B"),
            F.bp("efficiency_bp", default=7000),
            F.status("active", "absent", "left"),
        ),
        transitions={"active": ("absent", "left"), "absent": ("active", "left"), "left": ()},
        has_created_at=False,
        create_permission="production",
    ),
    E(
        "production-entry",
        "production_entries",
        (
            F.ref_to("line_id", "sewing_lines"),
            F.ref_to("po_id", "purchase_orders"),
            F.day("entry_date"),
            F.integer("hour"),
            F.nonnegative("produced"),
            F.nonnegative("defects"),
            F.nonnegative("operators_present"),
        ),
        status_field="",
        has_created_at=False,
        create_permission="production",
    ),
    E(
        "inspection",
        "inspections",
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.choice("kind", INSPECTION_KINDS, "endline"),
            F.positive("lot_size"),
            F.positive("sample_size"),
            F.nonnegative("accept_no"),
            F.positive("reject_no"),
            F.nonnegative("defects_found"),
            F.choice("result", ("pending", "accept", "reject"), "pending"),
            F.text("inspector", required=False, default=""),
            F.day("inspected_date", required=False, default=""),
            F.status("open", "closed"),
        ),
        transitions={"open": ("closed",), "closed": ()},
        create_permission="quality",
        guarded_fields=("sample_size", "accept_no", "reject_no", "defects_found", "result"),
        guarded_transitions=("closed",),
    ),
    E(
        "defect-record",
        "defect_records",
        (
            F.ref_to("inspection_id", "inspections"),
            F.text("defect_code"),
            F.choice("category", DEFECT_CATEGORIES, "stitching"),
            F.positive("count"),
            F.choice("severity", SEVERITIES, "major"),
        ),
        status_field="",
        has_created_at=False,
        create_permission="quality",
    ),
    E(
        "rework-order",
        "rework_orders",
        (
            F.code(),
            F.ref_to("bundle_id", "bundles"),
            F.text("defect_code"),
            F.positive("quantity"),
            F.status("open", "in_progress", "done", "scrapped"),
            F.day("opened_date"),
            F.day("closed_date", required=False, default=""),
        ),
        transitions={
            "open": ("in_progress", "scrapped"),
            "in_progress": ("done", "scrapped"),
            "done": (),
            "scrapped": (),
        },
        create_permission="quality",
    ),
    E(
        "carton",
        "cartons",
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.text("colour"),
            F.text("size_mix"),
            F.positive("quantity"),
            F.decimal("gross_weight_kg", required=False, default="0", high="1000"),
            F.status("packed", "labelled", "shipped", "held"),
        ),
        transitions={
            "packed": ("labelled", "held"),
            "labelled": ("shipped", "held"),
            "held": ("packed", "labelled"),
            "shipped": (),
        },
        create_permission="production",
        guarded_transitions=("shipped",),
    ),
    E(
        "shipment",
        "shipments",
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.day("ship_date"),
            F.choice("method", SHIP_METHODS, "sea"),
            F.positive("quantity"),
            F.text("tracking_ref", required=False, default=""),
            F.status("booked", "loaded", "in_transit", "delivered", "cancelled"),
        ),
        transitions={
            "booked": ("loaded", "cancelled"),
            "loaded": ("in_transit",),
            "in_transit": ("delivered",),
            "delivered": (),
            "cancelled": (),
        },
    ),
    E(
        "invoice",
        "invoices",
        (
            F.code(),
            F.ref_to("buyer_id", "buyers"),
            F.ref_to("po_id", "purchase_orders"),
            F.cents("amount_cents"),
            F.day("issued_date"),
            F.day("due_date"),
            F.cents("paid_cents", required=False, default="0"),
            F.status("issued", "part_paid", "paid", "overdue", "void"),
        ),
        transitions={
            "issued": ("part_paid", "paid", "overdue", "void"),
            "part_paid": ("paid", "overdue"),
            "overdue": ("part_paid", "paid"),
            "paid": (),
            "void": (),
        },
        create_permission="finance",
        guarded_fields=("paid_cents",),
        guarded_transitions=("part_paid", "paid"),
    ),
    E(
        "certificate",
        "certificates",
        (
            F.code(),
            F.choice("kind", CERT_KINDS, "social_audit"),
            F.text("issuer"),
            F.text("scope", required=False, default=""),
            F.day("issued_date"),
            F.day("expiry_date"),
            F.status("valid", "expiring", "expired", "revoked"),
        ),
        transitions={
            "valid": ("expiring", "expired", "revoked"),
            "expiring": ("valid", "expired", "revoked"),
            "expired": ("valid",),
            "revoked": (),
        },
        create_permission="quality",
    ),
    E(
        "tna-task",
        "tna_tasks",
        (
            F.ref_to("po_id", "purchase_orders"),
            F.text("name"),
            F.text("owner", required=False, default=""),
            F.day("planned_date"),
            F.day("done_date", required=False, default=""),
            F.status("pending", "done", "blocked", "waived"),
        ),
        transitions={
            "pending": ("done", "blocked", "waived"),
            "blocked": ("pending", "done", "waived"),
            "done": (),
            "waived": (),
        },
        has_created_at=False,
    ),
    E(
        "audit-finding",
        "audit_findings",
        (
            F.code(),
            F.ref_to("buyer_id", "buyers", required=False),
            F.choice("category", FINDING_CATEGORIES, "quality"),
            F.choice("severity", SEVERITIES, "minor"),
            F.text("description"),
            F.day("due_date"),
            F.status("open", "corrective_action", "verified", "closed"),
        ),
        transitions={
            "open": ("corrective_action",),
            "corrective_action": ("verified", "open"),
            "verified": ("closed",),
            "closed": (),
        },
        create_permission="quality",
        guarded_transitions=("closed",),
    ),
)
