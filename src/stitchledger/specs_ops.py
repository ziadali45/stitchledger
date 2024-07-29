"""Operations entity declarations: cutting, sewing, quality, shipment."""

from __future__ import annotations

from stitchledger.spec_types import Entity

# E = entity row; fields are compact spec strings (see spec_types).
E = Entity

# Bundle stage order, shared with the production domain rules.
STAGES = ("cut", "sewing", "finishing", "packing", "shipped")


OPS_ENTITIES: tuple[Entity, ...] = (
    E(
        "cut-plan",
        "cut_plans",
        "code po_id:ref=purchase_orders marker_length_m:decimal=0..100 plies:pos "
        "efficiency_bp:bp=0 planned_qty:pos status:status=planned/cutting/cut/cancelled",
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
        "code cut_plan_id:ref=cut_plans colour size quantity:pos "
        "stage:choice=cut/sewing/finishing/packing/shipped@cut "
        "status:status=open/complete/rework/shipped/short",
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
        "code name operators:pos shift_minutes:pos=480 status:status=active/idle/maintenance",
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
        "line_id:ref=sewing_lines operator_code name skill_grade:choice=A/B/C/D@B "
        "efficiency_bp:bp=7000 status:status=active/absent/left",
        transitions={"active": ("absent", "left"), "absent": ("active", "left"), "left": ()},
        has_created_at=False,
        create_permission="production",
    ),
    E(
        "production-entry",
        "production_entries",
        "line_id:ref=sewing_lines po_id:ref=purchase_orders entry_date:date hour:int "
        "produced:nonneg=0 defects:nonneg=0 operators_present:nonneg=0",
        status_field="",
        has_created_at=False,
        create_permission="production",
    ),
    E(
        "inspection",
        "inspections",
        "code po_id:ref=purchase_orders "
        "kind:choice=inline/endline/final/fabric/pre_shipment@endline lot_size:pos sample_size:pos "
        "accept_no:nonneg=0 reject_no:pos defects_found:nonneg=0 "
        "result:choice=pending/accept/reject@pending inspector? inspected_date?:date "
        "status:status=open/closed",
        transitions={"open": ("closed",), "closed": ()},
        create_permission="quality",
        guarded_fields=("sample_size", "accept_no", "reject_no", "defects_found", "result"),
        guarded_transitions=("closed",),
    ),
    E(
        "defect-record",
        "defect_records",
        "inspection_id:ref=inspections defect_code "
        "category:choice=stitching/fabric/measurement/appearance/trim/labelling/packing@stitching "
        "count:pos severity:choice=critical/major/minor@major",
        status_field="",
        has_created_at=False,
        create_permission="quality",
    ),
    E(
        "rework-order",
        "rework_orders",
        "code bundle_id:ref=bundles defect_code quantity:pos "
        "status:status=open/in_progress/done/scrapped opened_date:date closed_date?:date",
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
        "code po_id:ref=purchase_orders colour size_mix quantity:pos "
        "gross_weight_kg?:decimal=0..1000 status:status=packed/labelled/shipped/held",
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
        "code po_id:ref=purchase_orders ship_date:date method:choice=sea/air/road/rail/courier@sea "
        "quantity:pos tracking_ref? status:status=booked/loaded/in_transit/delivered/cancelled",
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
        "code buyer_id:ref=buyers po_id:ref=purchase_orders amount_cents:cents issued_date:date "
        "due_date:date paid_cents:cents=0 status:status=issued/part_paid/paid/overdue/void",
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
        "code "
        "kind:choice=social_audit/quality_system/organic/recycled/"
        "chemical/fire_safety@social_audit "
        "issuer scope? issued_date:date expiry_date:date "
        "status:status=valid/expiring/expired/revoked",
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
        "po_id:ref=purchase_orders name owner? planned_date:date done_date?:date "
        "status:status=pending/done/blocked/waived",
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
        "code buyer_id?:ref=buyers "
        "category:choice=labour/safety/environment/quality/documentation/chemical@quality "
        "severity:choice=critical/major/minor@minor description due_date:date "
        "status:status=open/corrective_action/verified/closed",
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
