"""Operations entity declarations: cutting, sewing, quality, shipment."""

from __future__ import annotations

from stitchledger.spec_parse import entities
from stitchledger.spec_types import Entity

# Bundle stage order, shared with the production domain rules.
STAGES = ("cut", "sewing", "finishing", "packing", "shipped")

OPS_ENTITIES: tuple[Entity, ...] = entities(
    "cut-plan | code po_id:ref=purchase_orders marker_length_m:decimal=0..100 plies:pos "
    "efficiency_bp:bp=0 planned_qty:pos status:status=planned/cutting/cut/cancelled | "
    "planned>cutting,cancelled cutting>cut,cancelled cut> cancelled> | create=production "
    "guarded_to=cutting validators=cutplan_floor",
    "bundle | code cut_plan_id:ref=cut_plans colour size quantity:pos "
    "stage:choice=cut/sewing/finishing/packing/shipped@cut "
    "status:status=open/complete/rework/shipped/short | open>complete,rework,short "
    "rework>open,complete,short complete>shipped short> shipped> | create=production "
    "guarded_to=shipped validators=bundle_quantity "
    "create_validators=bundle_plan_cap,bundle_matrix",
    "sewing-line | code name operators:pos shift_minutes:pos=480 "
    "status:status=active/idle/maintenance | active>idle,maintenance idle>active,maintenance "
    "maintenance>active,idle | create=production validators=line_roster",
    "line-operator | line_id:ref=sewing_lines operator_code name skill_grade:choice=A/B/C/D@B "
    "efficiency_bp:bp=7000 status:status=active/absent/left | active>absent,left "
    "absent>active,left left> | create=production created=no "
    "create_validators=line_operator_unique",
    "production-entry | line_id:ref=sewing_lines po_id:ref=purchase_orders entry_date:date "
    "hour:int=0..23 produced:nonneg=0 defects:nonneg=0 operators_present:nonneg=0 |  | "
    "create=production status=none created=no create_validators=production_entry_bounds",
    "inspection | code po_id:ref=purchase_orders "
    "kind:choice=inline/endline/final/fabric/pre_shipment@endline lot_size:pos sample_size:pos "
    "accept_no:nonneg=0 reject_no:pos defects_found:nonneg=0 "
    "result:choice=pending/accept/reject@pending inspector? inspected_date?:date "
    "status:status=open/closed | open>closed closed> | create=quality "
    "guarded=sample_size,accept_no,reject_no,defects_found,result guarded_to=closed "
    "validators=inspection_floor",
    "defect-record | inspection_id:ref=inspections defect_code "
    "category:choice=stitching/fabric/measurement/appearance/trim/labelling/packing@stitching "
    "count:pos severity:choice=critical/major/minor@major |  | create=quality status=none "
    "created=no create_validators=defect_record_cap",
    "rework-order | code bundle_id:ref=bundles defect_code quantity:pos "
    "status:status=open/in_progress/done/scrapped opened_date:date closed_date?:date | "
    "open>in_progress,scrapped in_progress>done,scrapped done> scrapped> | create=quality "
    "create_validators=rework_bundle_cap",
    "carton | code po_id:ref=purchase_orders colour size_mix quantity:pos "
    "gross_weight_kg?:decimal=0..1000 status:status=packed/labelled/shipped/held | "
    "packed>labelled,held labelled>shipped,held held>packed,labelled shipped> | "
    "create=production guarded_to=shipped validators=carton_reassign",
    "shipment | code po_id:ref=purchase_orders ship_date:date "
    "method:choice=sea/air/road/rail/courier@sea quantity:pos tracking_ref? "
    "status:status=booked/loaded/in_transit/delivered/cancelled | booked>loaded,cancelled "
    "loaded>in_transit in_transit>delivered delivered> cancelled> | validators=shipment_floor",
    "invoice | code buyer_id:ref=buyers po_id:ref=purchase_orders amount_cents:cents "
    "issued_date:date due_date:date paid_cents:cents=0 "
    "status:status=issued/part_paid/paid/overdue/void | issued>part_paid,paid,overdue,void "
    "part_paid>paid,overdue overdue>part_paid,paid paid> void> | create=finance money=buyer "
    "guarded=paid_cents guarded_to=part_paid,paid validators=invoice_floor "
    "create_validators=invoice_buyer_match,invoice_cumulative_cap",
    "certificate | code "
    "kind:choice=social_audit/quality_system/organic/recycled/chemical/fire_safety@social_audit "
    "issuer scope? issued_date:date expiry_date:date "
    "status:status=valid/expiring/expired/revoked | valid>expiring,expired,revoked "
    "expiring>valid,expired,revoked expired>valid revoked> | create=quality",
    "tna-task | po_id:ref=purchase_orders name owner? planned_date:date done_date?:date "
    "status:status=pending/done/blocked/waived | pending>done,blocked,waived "
    "blocked>pending,done,waived done> waived> | created=no",
    "audit-finding | code buyer_id?:ref=buyers "
    "category:choice=labour/safety/environment/quality/documentation/chemical@quality "
    "severity:choice=critical/major/minor@minor description due_date:date "
    "status:status=open/corrective_action/verified/closed | open>corrective_action "
    "corrective_action>verified,open verified>closed closed> | create=quality guarded_to=closed",
)
