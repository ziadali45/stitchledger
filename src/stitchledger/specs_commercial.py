"""Commercial entity declarations: penalties, samples, incentives."""

from __future__ import annotations

from stitchledger.spec_types import Entity

E = Entity

COMMERCIAL_ENTITIES: tuple[Entity, ...] = (
    E(
        "penalty-accrual",
        "penalty_accruals",
        "code po_id:ref=purchase_orders week_no:pos days_late:nonneg=0 amount_cents:cents=0 "
        "accrued_date:date waiver_reason? status:status=accrued/invoiced/waived/settled",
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
        "code po_id:ref=purchase_orders amount_cents:cents=0 paid_cents:cents=0 "
        "reason?:text=late+delivery+penalty issued_date:date "
        "status:status=issued/accepted/disputed/settled",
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
        "code style_id:ref=styles po_id?:ref=purchase_orders "
        "kind:choice=proto/fit/pp/size_set/shipment@fit sent_date:date due_date:date "
        "round_no:nonneg=1 decision_date? decided_by? comments? "
        "status:status=sent/approved/rejected/revise/withdrawn",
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
        "code sample_id:ref=samples area comment severity:choice=minor/major/critical@major "
        "status:status=open/addressed/verified",
        transitions={"open": ("addressed",), "addressed": ("verified", "open"), "verified": ()},
        create_permission="quality",
        guarded_transitions=("verified",),
    ),
    E(
        "incentive-scheme",
        "incentive_schemes",
        "code name threshold_bp:bp=8000 rate_cents_per_piece:cents dhu_limit:decimal=0..100 "
        "cap_cents_per_operator:cents=0 status:status=active/retired",
        transitions={"active": ("retired",), "retired": ()},
        create_permission="finance",
    ),
    E(
        "incentive-payout",
        "incentive_payouts",
        "code scheme_id:ref=incentive_schemes line_id:ref=sewing_lines operator_code period "
        "pieces:nonneg=0 efficiency_bp:bp=0 amount_cents:cents=0 reason? "
        "status:status=calculated/approved/paid",
        transitions={"calculated": ("approved",), "approved": ("paid",), "paid": ()},
        create_permission="finance",
        # Pieces, efficiency and amount are computed from production
        # entries; approval and payment are domain-owned transitions.
        guarded_fields=("pieces", "efficiency_bp", "amount_cents", "reason"),
        guarded_transitions=("approved", "paid"),
    ),
    E(
        "order-amendment",
        "order_amendments",
        "code po_id:ref=purchase_orders kind:choice=quantity/price/ship_date "
        "new_quantity?:pos new_price_cents?:cents new_ship_date? reason? "
        "status:status=proposed/approved/applied/rejected",
        transitions={
            "proposed": ("approved", "rejected"),
            "approved": ("applied", "rejected"),
            "applied": (),
            "rejected": (),
        },
        # Approval is an approver decision and applying rewrites the
        # purchase order, so neither is a generic transition.
        guarded_transitions=("approved", "applied"),
    ),
    E(
        "subcontract-order",
        "subcontract_orders",
        "code po_id:ref=purchase_orders vendor "
        "process:choice=sewing/embroidery/printing/washing/finishing "
        "quantity:pos rate_cents_per_piece:cents sent_date:date due_date:date "
        "received_qty:nonneg=0 rejected_qty:nonneg=0 "
        "status:status=sent/partially_received/received/closed/cancelled",
        transitions={
            "sent": ("partially_received", "received", "cancelled"),
            "partially_received": ("received", "closed", "cancelled"),
            "received": ("closed",),
            "closed": (),
            "cancelled": (),
        },
        # Received and rejected quantities accumulate through the
        # receive command; status follows the accounted total.
        guarded_fields=("received_qty", "rejected_qty"),
        guarded_transitions=("partially_received", "received", "closed"),
    ),
    E(
        "operator-certification",
        "operator_certifications",
        "code operator_code "
        "skill:choice=sewing/overlock/flatlock/quality/cutting/pressing "
        "level:choice=basic/intermediate/advanced@basic "
        "issued_date:date expiry_date:date "
        "status:status=active/expired/revoked",
        transitions={
            "active": ("expired", "revoked"),
            "expired": ("active", "revoked"),
            "revoked": (),
        },
        create_permission="quality",
        # Expiry is a date fact, not a decision: the board reports it
        # and renewal is the domain command that reactivates.
        guarded_transitions=("expired", "active"),
    ),
)
