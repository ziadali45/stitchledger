"""Round-2 entity declarations: grading, fabric tests, finishing, finance.

Same declared-row shape as specs_core/specs_ops; guarded fields and
transitions mark values owned by a domain command (test verdict, LC
amount) so generic create/update/transition cannot write them.
"""

from __future__ import annotations

from stitchledger.spec_types import Entity, Field

E = Entity
F = Field

TEST_KINDS = ("shrinkage", "colourfastness", "gsm_check", "width_check", "ph", "formaldehyde")
PROCESSES = ("wash", "iron", "press", "fold", "tag", "pack")
COST_CATEGORIES = ("fabric", "trim", "labour", "overhead", "freight", "other")

MORE_ENTITIES: tuple[Entity, ...] = (
    E(
        "grade-rule",
        "grade_rules",
        (
            F.ref_to("style_id", "styles"),
            F.text("size"),
            F.text("measurement"),
            F.decimal("base_value", high="10000"),
            F.decimal("grade_step", high="1000"),
            F.decimal("tolerance", required=False, default="0", high="1000"),
        ),
        status_field="",
        has_created_at=False,
    ),
    E(
        "fabric-test",
        "fabric_tests",
        (
            F.code(),
            F.ref_to("roll_id", "fabric_rolls"),
            F.choice("kind", TEST_KINDS, "shrinkage"),
            F.decimal("result_value", low="-1000", high="10000"),
            F.decimal("limit_value", low="-1000", high="10000"),
            F.text("unit", required=False, default="%"),
            F.choice("verdict", ("pending", "pass", "fail"), "pending"),
            F.status("open", "closed"),
        ),
        transitions={"open": ("closed",), "closed": ()},
        create_permission="fabric",
        guarded_fields=("verdict",),
        guarded_transitions=("closed",),
    ),
    E(
        "remnant",
        "remnants",
        (
            F.code(),
            F.ref_to("roll_id", "fabric_rolls"),
            F.decimal("metres", high="100000"),
            F.text("colour", required=False, default=""),
            F.text("shade_lot", required=False, default=""),
            F.status("available", "reserved", "used", "scrapped"),
        ),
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
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.choice("process", PROCESSES, "wash"),
            F.positive("quantity"),
            F.nonnegative("defects"),
            F.day("entry_date"),
            F.status("open", "done", "rework"),
        ),
        transitions={"open": ("done", "rework"), "rework": ("open", "done"), "done": ()},
        create_permission="production",
    ),
    E(
        "shipment-carton",
        "shipment_cartons",
        (F.ref_to("shipment_id", "shipments"), F.ref_to("carton_id", "cartons")),
        status_field="",
        has_created_at=False,
    ),
    E(
        "lc-milestone",
        "lc_milestones",
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.text("name"),
            F.bp("pct_bp"),
            F.cents("amount_cents", required=False, default="0"),
            F.day("due_date"),
            F.status("pending", "due", "claimed", "paid", "overdue"),
        ),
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
        (
            F.code(),
            F.ref_to("finding_id", "audit_findings"),
            F.text("action"),
            F.text("owner", required=False, default=""),
            F.day("due_date"),
            F.text("evidence", required=False, default=""),
            F.status("open", "in_progress", "done", "verified", "overdue"),
        ),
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
        (
            F.ref_to("po_id", "purchase_orders"),
            F.choice("category", COST_CATEGORIES, "fabric"),
            F.cents("amount_cents"),
            F.day("recorded_date"),
            F.text("note", required=False, default=""),
        ),
        status_field="",
        has_created_at=False,
        create_permission="finance",
    ),
    E(
        "chemical-restriction",
        "chemical_restrictions",
        (
            F.code(),
            F.text("substance"),
            F.decimal("limit_value", high="1000000"),
            F.text("unit", required=False, default="mg/kg"),
            F.text("applies_to", required=False, default=""),
            F.status("active", "superseded"),
        ),
        transitions={"active": ("superseded",), "superseded": ()},
        create_permission="quality",
    ),
)
