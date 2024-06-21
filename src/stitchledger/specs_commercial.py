"""Commercial entity declarations: penalties, samples, incentives."""

from __future__ import annotations

from stitchledger.spec_types import Entity, Field

E = Entity
F = Field

COMMERCIAL_ENTITIES: tuple[Entity, ...] = (
    E(
        "penalty-accrual",
        "penalty_accruals",
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.positive("week_no"),
            F.nonnegative("days_late"),
            F.cents("amount_cents", required=False, default="0"),
            F.day("accrued_date"),
            F.text("waiver_reason", required=False, default=""),
            F.status("accrued", "invoiced", "waived", "settled"),
        ),
        transitions={
            "accrued": ("invoiced", "waived"),
            "invoiced": ("settled",),
            "waived": (),
            "settled": (),
        },
        create_permission="finance",
        # The amount is computed from the order penalty clause, never
        # typed in; every status move is a domain command.
        guarded_fields=("amount_cents", "waiver_reason"),
        guarded_transitions=("invoiced", "waived", "settled"),
    ),
    E(
        "debit-note",
        "debit_notes",
        (
            F.code(),
            F.ref_to("po_id", "purchase_orders"),
            F.cents("amount_cents", required=False, default="0"),
            F.cents("paid_cents", required=False, default="0"),
            F.text("reason", required=False, default="late delivery penalty"),
            F.day("issued_date"),
            F.status("issued", "accepted", "disputed", "settled"),
        ),
        transitions={
            "issued": ("accepted", "disputed"),
            "accepted": ("settled", "disputed"),
            "disputed": ("accepted",),
            "settled": (),
        },
        create_permission="finance",
        guarded_fields=("amount_cents", "paid_cents"),
        guarded_transitions=("settled",),
    ),
    E(
        "sample",
        "samples",
        (
            F.code(),
            F.ref_to("style_id", "styles"),
            F.ref_to("po_id", "purchase_orders", required=False),
            F.choice("kind", ("proto", "fit", "pp", "size_set", "shipment"), "fit"),
            F.day("sent_date"),
            F.day("due_date"),
            F.nonnegative("round_no", default=1),
            F.text("decision_date", required=False, default=""),
            F.text("decided_by", required=False, default=""),
            F.text("comments", required=False, default=""),
            F.status("sent", "approved", "rejected", "revise", "withdrawn"),
        ),
        transitions={
            "sent": ("approved", "rejected", "revise", "withdrawn"),
            "revise": ("sent", "withdrawn"),
            "rejected": ("sent", "withdrawn"),
            "approved": (),
            "withdrawn": (),
        },
        # Decisions and resubmission rounds are domain-owned: approval
        # checks open critical comments, resubmit increments the round.
        guarded_fields=("round_no", "decision_date", "decided_by"),
        guarded_transitions=("approved", "rejected", "revise", "sent"),
    ),
    E(
        "fit-comment",
        "fit_comments",
        (
            F.code(),
            F.ref_to("sample_id", "samples"),
            F.text("area"),
            F.text("comment"),
            F.choice("severity", ("minor", "major", "critical"), "major"),
            F.status("open", "addressed", "verified"),
        ),
        transitions={"open": ("addressed",), "addressed": ("verified", "open"), "verified": ()},
        create_permission="quality",
        guarded_transitions=("verified",),
    ),
    E(
        "incentive-scheme",
        "incentive_schemes",
        (
            F.code(),
            F.text("name"),
            F.bp("threshold_bp", default=8000),
            F.cents("rate_cents_per_piece"),
            F.decimal("dhu_limit", low="0", high="100"),
            F.cents("cap_cents_per_operator", required=False, default="0"),
            F.status("active", "retired"),
        ),
        transitions={"active": ("retired",), "retired": ()},
        create_permission="finance",
    ),
    E(
        "incentive-payout",
        "incentive_payouts",
        (
            F.code(),
            F.ref_to("scheme_id", "incentive_schemes"),
            F.ref_to("line_id", "sewing_lines"),
            F.text("operator_code"),
            F.text("period"),
            F.nonnegative("pieces"),
            F.bp("efficiency_bp", default=0),
            F.cents("amount_cents", required=False, default="0"),
            F.text("reason", required=False, default=""),
            F.status("calculated", "approved", "paid"),
        ),
        transitions={"calculated": ("approved",), "approved": ("paid",), "paid": ()},
        create_permission="finance",
        # Pieces, efficiency and amount are computed from production
        # entries; approval and payment are domain-owned transitions.
        guarded_fields=("pieces", "efficiency_bp", "amount_cents", "reason"),
        guarded_transitions=("approved", "paid"),
    ),
)
