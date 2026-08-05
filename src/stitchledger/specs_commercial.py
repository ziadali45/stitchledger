"""Commercial entity declarations: penalties, samples, incentives."""

from __future__ import annotations

from stitchledger.spec_parse import entities
from stitchledger.spec_types import Entity

COMMERCIAL_ENTITIES: tuple[Entity, ...] = entities(
    "penalty-accrual | code po_id:ref=purchase_orders debit_note_id?:ref=debit_notes "
    "week_no:pos days_late:nonneg=0 "
    "amount_cents:cents=0 accrued_date:date waiver_reason? "
    "status:status=accrued/invoiced/waived/settled | accrued>invoiced,waived invoiced>settled "
    "waived> settled> | create=finance guarded=amount_cents,waiver_reason,debit_note_id "
    "guarded_to=invoiced,waived,settled validators=penalty_reassign money=buyer",
    "debit-note | code po_id:ref=purchase_orders amount_cents:cents=0 paid_cents:cents=0 "
    "reason?:text=late+delivery+penalty issued_date:date "
    "status:status=issued/accepted/disputed/settled | issued>accepted,disputed "
    "accepted>settled,disputed disputed>accepted settled> | create=finance "
    "guarded=amount_cents,paid_cents guarded_to=settled validators=debit_reassign money=buyer",
    "sample | code style_id:ref=styles po_id?:ref=purchase_orders "
    "kind:choice=proto/fit/pp/size_set/shipment@fit sent_date:date due_date:date "
    "round_no:nonneg=1 decision_date?:date decided_by? comments? "
    "status:status=sent/approved/rejected/revise/withdrawn | "
    "sent>approved,rejected,revise,withdrawn revise>sent,withdrawn rejected>sent,withdrawn "
    "approved> withdrawn> | guarded=round_no,decision_date,decided_by "
    "guarded_to=approved,rejected,revise,sent validators=sample_reassign",
    "fit-comment | code sample_id:ref=samples area comment "
    "severity:choice=minor/major/critical@major status:status=open/addressed/verified | "
    "open>addressed addressed>verified,open verified> | create=quality guarded_to=verified",
    "incentive-scheme | code name threshold_bp:bp=8000 rate_cents_per_piece:cents "
    "dhu_limit:decimal=0z..100 cap_cents_per_operator:cents=0 status:status=active/retired | "
    "active>retired retired> | create=finance",
    "incentive-payout | code scheme_id:ref=incentive_schemes line_id:ref=sewing_lines "
    "operator_code period pieces:nonneg=0 efficiency_bp:bp=0 amount_cents:cents=0 reason? "
    "status:status=calculated/approved/paid | calculated>approved approved>paid paid> | "
    "create=finance guarded=pieces,efficiency_bp,amount_cents,reason guarded_to=approved,paid",
    "order-amendment | code po_id:ref=purchase_orders kind:choice=quantity/price/ship_date "
    "new_quantity?:pos new_price_cents?:cents new_ship_date?:date reason? "
    "status:status=proposed/approved/applied/rejected | proposed>approved,rejected "
    "approved>applied,rejected applied> rejected> | guarded_to=approved,applied money=buyer",
    "subcontract-order | code po_id:ref=purchase_orders vendor "
    "process:choice=sewing/embroidery/printing/washing/finishing quantity:pos "
    "rate_cents_per_piece:cents sent_date:date due_date:date received_qty:nonneg=0 "
    "rejected_qty:nonneg=0 status:status=sent/partially_received/received/closed/cancelled | "
    "sent>partially_received,received,cancelled partially_received>received,closed,cancelled "
    "received>closed closed> cancelled> | guarded=received_qty,rejected_qty "
    "guarded_to=partially_received,received,closed validators=subcontract_floor "
    "create_validators=subcontract_cap",
    "operator-certification | code operator_code "
    "skill:choice=sewing/overlock/flatlock/quality/cutting/pressing "
    "level:choice=basic/intermediate/advanced@basic issued_date:date expiry_date:date "
    "status:status=active/expired/revoked | active>expired,revoked expired>active,revoked "
    "revoked> | create=quality guarded_to=expired,active",
)
