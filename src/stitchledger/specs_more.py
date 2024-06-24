"""Round-2 entity declarations: grading, fabric tests, finishing, finance.

Same declared-row shape as specs_core/specs_ops; guarded fields and
transitions mark values owned by a domain command (test verdict, LC
amount) so generic create/update/transition cannot write them.
"""

from __future__ import annotations

from stitchledger.spec_types import Entity

E = Entity

# Finishing process order, shared with the finishing domain rules.
PROCESSES = ("wash", "iron", "press", "fold", "tag", "pack")


MORE_ENTITIES: tuple[Entity, ...] = (
    E(
        "grade-rule",
        "grade_rules",
        "style_id:ref=styles size measurement base_value:decimal=0..10000 "
        "grade_step:decimal=0..1000 tolerance?:decimal=0..1000",
        status_field="",
        has_created_at=False,
    ),
    E(
        "fabric-test",
        "fabric_tests",
        "code roll_id:ref=fabric_rolls "
        "kind:choice=shrinkage/colourfastness/gsm_check/width_check/ph/formaldehyde@shrinkage "
        "result_value:decimal=-1000..10000 limit_value:decimal=-1000..10000 unit?:text=% "
        "verdict:choice=pending/pass/fail@pending status:status=open/closed",
        transitions={"open": ("closed",), "closed": ()},
        create_permission="fabric",
        guarded_fields=("verdict",),
        guarded_transitions=("closed",),
    ),
    E(
        "remnant",
        "remnants",
        "code roll_id:ref=fabric_rolls metres:decimal=0..100000 colour? shade_lot? "
        "status:status=available/reserved/used/scrapped",
        transitions={
            "available": ("reserved", "used", "scrapped"),
            "reserved": ("available", "used", "scrapped"),
            "used": (),
            "scrapped": (),
        },
        create_permission="fabric",
    ),
    E(
        "finishing-entry",
        "finishing_entries",
        "code po_id:ref=purchase_orders process:choice=wash/iron/press/fold/tag/pack@wash "
        "quantity:pos defects:nonneg=0 entry_date:date status:status=open/done/rework",
        transitions={"open": ("done", "rework"), "rework": ("open", "done"), "done": ()},
        create_permission="production",
    ),
    E(
        "shipment-carton",
        "shipment_cartons",
        "shipment_id:ref=shipments carton_id:ref=cartons",
        status_field="",
        has_created_at=False,
    ),
    E(
        "lc-milestone",
        "lc_milestones",
        "code po_id:ref=purchase_orders name pct_bp:bp=0 amount_cents:cents=0 due_date:date "
        "status:status=pending/due/claimed/paid/overdue",
        transitions={
            "pending": ("due", "overdue"),
            "due": ("claimed", "overdue"),
            "overdue": ("claimed",),
            "claimed": ("paid",),
            "paid": (),
        },
        create_permission="finance",
        guarded_fields=("amount_cents",),
        guarded_transitions=("claimed", "paid"),
    ),
    E(
        "capa-action",
        "capa_actions",
        "code finding_id:ref=audit_findings action owner? due_date:date evidence? "
        "status:status=open/in_progress/done/verified/overdue",
        transitions={
            "open": ("in_progress", "overdue"),
            "in_progress": ("done", "overdue"),
            "overdue": ("in_progress", "done"),
            "done": ("verified", "in_progress"),
            "verified": (),
        },
        create_permission="quality",
        guarded_transitions=("verified",),
    ),
    E(
        "cost-actual",
        "cost_actuals",
        "po_id:ref=purchase_orders "
        "category:choice=fabric/trim/labour/overhead/freight/other@fabric amount_cents:cents "
        "recorded_date:date note?",
        status_field="",
        has_created_at=False,
        create_permission="finance",
    ),
    E(
        "chemical-restriction",
        "chemical_restrictions",
        "code substance limit_value:decimal=0..1000000 unit?:text=mg/kg applies_to? "
        "status:status=active/superseded",
        transitions={"active": ("superseded",), "superseded": ()},
        create_permission="quality",
    ),
)
