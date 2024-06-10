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
)
