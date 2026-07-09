"""Round-2 entity declarations: grading, fabric tests, finishing, finance.

Same declared-row shape as specs_core/specs_ops; guarded fields and
transitions mark values owned by a domain command (test verdict, LC
amount) so generic create/update/transition cannot write them."""

from __future__ import annotations

from stitchledger.spec_parse import entities
from stitchledger.spec_types import Entity

# Finishing process order, shared with the finishing domain rules.
PROCESSES = ("wash", "iron", "press", "fold", "tag", "pack")

MORE_ENTITIES: tuple[Entity, ...] = entities(
    "grade-rule | style_id:ref=styles size measurement base_value:decimal=0..10000 "
    "grade_step:decimal=0..1000 tolerance?:decimal=0..1000 |  | status=none created=no",
    "fabric-test | code roll_id:ref=fabric_rolls "
    "kind:choice=shrinkage/colourfastness/gsm_check/width_check/ph/formaldehyde@shrinkage "
    "result_value:decimal=-1000..10000 limit_value:decimal=-1000..10000 unit?:text=% "
    "verdict:choice=pending/pass/fail@pending status:status=open/closed | open>closed closed> | "
    "create=fabric guarded=verdict guarded_to=closed",
    "remnant | code roll_id:ref=fabric_rolls metres:decimal=0..100000 colour? shade_lot? "
    "status:status=available/reserved/used/scrapped | available>reserved,used,scrapped "
    "reserved>available,used,scrapped used> scrapped> | create=fabric "
    "create_validators=remnant_roll_cap",
    "finishing-entry | code po_id:ref=purchase_orders "
    "process:choice=wash/iron/press/fold/tag/pack@wash quantity:pos defects:nonneg=0 "
    "entry_date:date status:status=open/done/rework | open>done,rework rework>open,done done> | "
    "create=production create_validators=finishing_process_cap",
    "shipment-carton | shipment_id:ref=shipments carton_id:ref=cartons |  | status=none created=no "
    "guarded=shipment_id,carton_id",
    "lc-milestone | code po_id:ref=purchase_orders name pct_bp:bp=0 amount_cents:cents=0 "
    "due_date:date status:status=pending/due/claimed/paid/overdue | pending>due,overdue "
    "due>claimed,overdue overdue>claimed claimed>paid paid> | create=finance "
    "guarded=amount_cents guarded_to=claimed,paid validators=lc_terms money=buyer "
    "create_validators=lc_share_cap",
    "capa-action | code finding_id:ref=audit_findings action owner? due_date:date evidence? "
    "status:status=open/in_progress/done/verified/overdue | open>in_progress,overdue "
    "in_progress>done,overdue overdue>in_progress,done done>verified,in_progress verified> | "
    "create=quality guarded_to=verified",
    "cost-actual | po_id:ref=purchase_orders "
    "category:choice=fabric/trim/labour/overhead/freight/other@fabric amount_cents:cents "
    "recorded_date:date note? |  | create=finance status=none created=no "
    "create_validators=cost_actual_order",
    "chemical-restriction | code substance limit_value:decimal=0z..1000000 unit?:text=mg/kg "
    "applies_to? status:status=active/superseded | active>superseded superseded> | "
    "create=quality create_validators=chemical_substance_unique",
)
