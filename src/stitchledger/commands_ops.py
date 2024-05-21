"""Round-2 operation commands: grading, materials, cutting, balancing,
finishing and trade rows over the shared adapter."""

from __future__ import annotations

from stitchledger.cli import Arg, Command, Context, num, opt, req
from stitchledger.commands_common import (
    AS_OF,
    KEY,
    adapt,
    fabric,
    finance,
    production,
    quality,
    query,
    ref,
    write,
)
from stitchledger.domain_balancing import line_balance, overtime_plan, skill_gaps, skill_matrix
from stitchledger.domain_capacity import capacity_by_week, material_requirements, tna_slack
from stitchledger.domain_compliance import (
    capa_overdue,
    capa_status,
    chemical_check,
    close_finding,
    composition_label,
    verify_capa,
)
from stitchledger.domain_cutting import bundle_tickets, cut_shortage, lay_check, start_cutting
from stitchledger.domain_finishing import (
    carton_ratio_plan,
    finishing_progress,
    link_shipment_cartons,
    shipment_cartons,
)
from stitchledger.domain_grading import allocate_matrix, consumption_by_size, grade_chart
from stitchledger.domain_materials import (
    close_fabric_test,
    remnant_stock,
    return_remnant,
    roll_test_summary,
    shade_allocation,
    shade_risk,
)
from stitchledger.domain_trade import buyer_scorecard, cost_variance, lc_schedule, move_lc_milestone
from stitchledger.render import Payload


def _matrix_allocate(ctx: Context, values: dict[str, object]) -> Payload:
    return allocate_matrix(
        ctx.db(),
        ref(ctx, "purchase_orders", values),
        colour=str(values["colour"]),
        ratio_spec=str(values["ratios"]),
        actor=ctx.actor,
        replace=bool(values["replace"]),
    )


def ops_commands() -> list[Command]:
    return [
        query(
            "style grade-chart",
            adapt(
                grade_chart,
                table="styles",
                fields=("base_size",),
                negative=lambda r: r["verdict"] == "drift",
            ),
            (KEY, opt("base_size", "M")),
            help="graded measurement chart with drift verdict",
        ),
        query(
            "style consumption-by-size",
            adapt(consumption_by_size, table="styles", fields=("base_size", "base_consumption")),
            (KEY, opt("base_size", "M"), req("base_consumption")),
            help="fabric consumption scaled by chest grading",
        ),
        write(
            "purchase-order matrix-allocate",
            _matrix_allocate,
            (KEY, req("colour"), req("ratios"), Arg("replace", kind="bool")),
            help="allocate PO quantity to sizes by ratio, exact total",
        ),
        fabric(
            "fabric-test verdict",
            adapt(close_fabric_test, actor=True),
            (KEY,),
            help="close a fabric test with its derived verdict",
        ),
        query(
            "fabric-roll tests",
            adapt(
                roll_test_summary, table="fabric_rolls", negative=lambda r: r["verdict"] == "fail"
            ),
            (KEY,),
            help="latest closed test verdict per kind for a roll",
        ),
        query(
            "fabric shade-plan",
            adapt(
                shade_allocation,
                fields=("fabric_code", "colour", "required_m", "allow_mixed_shade"),
                negative=lambda r: r["verdict"] != "covered",
            ),
            (
                req("fabric_code"),
                req("colour"),
                req("required_m"),
                Arg("allow_mixed_shade", kind="bool"),
            ),
            help="plan roll coverage by shade lot without mixing shades",
        ),
        fabric(
            "remnant return",
            adapt(return_remnant, actor=True, fields=("code", "metres")),
            (KEY, req("code"), req("metres")),
            help="return cut remnants from an issued roll to stock",
        ),
        query(
            "remnant stock",
            adapt(remnant_stock, fields=("colour",)),
            (opt("colour"),),
            help="available remnant metres by colour and shade lot",
        ),
        query(
            "cut-plan lay-check",
            adapt(lay_check, table="cut_plans", negative=lambda r: r["verdict"] != "covered"),
            (KEY,),
            help="lay fabric demand versus fabric committed to the order",
        ),
        query(
            "purchase-order bundle-tickets",
            adapt(bundle_tickets, table="purchase_orders"),
            (KEY,),
            help="deterministic bundle ticket list for an order",
        ),
        query(
            "purchase-order cut-shortage",
            adapt(
                cut_shortage, table="purchase_orders", negative=lambda r: r["verdict"] != "complete"
            ),
            (KEY,),
            help="ordered versus bundled pieces by colour and size",
        ),
        query(
            "style line-balance",
            adapt(
                line_balance, table="styles", fields=("operators", "shift_minutes", "efficiency_bp")
            ),
            (KEY, num("operators"), num("shift_minutes", 480), num("efficiency_bp", 10000)),
            help="operator allocation across operations with bottleneck pitch",
        ),
        query(
            "sewing-line skill-matrix",
            adapt(skill_matrix, table="sewing_lines"),
            (KEY,),
            help="operator headcount and efficiency by skill grade",
        ),
        query(
            "sewing-line skill-gaps",
            adapt(
                skill_gaps,
                table="sewing_lines",
                fields=("style_id",),
                negative=lambda r: r["verdict"] != "staffed",
            ),
            (KEY, req("style_id")),
            help="can active operators staff the style's graded operations",
        ),
        query(
            "sewing-line overtime-plan",
            adapt(
                overtime_plan,
                table="sewing_lines",
                fields=("style_id", "extra_minutes", "efficiency_bp"),
            ),
            (KEY, req("style_id"), num("extra_minutes"), num("efficiency_bp", 10000)),
            help="extra pieces from overtime minutes at balanced pitch",
        ),
        query(
            "purchase-order finishing-progress",
            adapt(finishing_progress, table="purchase_orders"),
            (KEY,),
            help="per-process finishing quantities against the order",
        ),
        query(
            "purchase-order carton-plan",
            adapt(
                carton_ratio_plan,
                table="purchase_orders",
                fields=("ratio_spec", "pieces_per_carton"),
                negative=lambda r: r["verdict"] != "planned",
            ),
            (KEY, req("ratio_spec"), num("pieces_per_carton")),
            help="cartons per size from matrix and ratio",
        ),
        write(
            "shipment link-cartons",
            adapt(link_shipment_cartons, actor=True, fields=("carton_codes",)),
            (KEY, req("carton_codes")),
            help="link packed cartons to a shipment packing list",
        ),
        query(
            "shipment cartons",
            adapt(
                shipment_cartons, table="shipments", negative=lambda r: r["verdict"] != "complete"
            ),
            (KEY,),
            help="packing list linked to a shipment",
        ),
        query(
            "purchase-order lc-schedule",
            adapt(
                lc_schedule,
                table="purchase_orders",
                date_field="as_of",
                negative=lambda r: r["verdict"] == "overdue",
            ),
            (KEY, AS_OF),
            help="LC milestone schedule with overdue derivation",
        ),
        finance(
            "lc-milestone claim",
            lambda ctx, values: move_lc_milestone(
                ctx.db(), values["key"], to_status="claimed", actor=ctx.actor
            ),
            (KEY,),
            mutation=True,
            help="claim a due LC milestone",
        ),
        finance(
            "lc-milestone pay",
            lambda ctx, values: move_lc_milestone(
                ctx.db(), values["key"], to_status="paid", actor=ctx.actor
            ),
            (KEY,),
            mutation=True,
            help="mark a claimed LC milestone paid",
        ),
        query(
            "purchase-order cost-variance",
            adapt(
                cost_variance,
                table="purchase_orders",
                negative=lambda r: r["verdict"] == "over_target",
            ),
            (KEY,),
            help="actual cost versus target cost and margin",
        ),
        query(
            "buyer scorecard",
            adapt(
                buyer_scorecard,
                table="buyers",
                date_field="as_of",
                negative=lambda r: r["verdict"] != "healthy",
            ),
            (KEY, AS_OF),
            help="orders, punctuality, payment and findings for a buyer",
        ),
        query(
            "chemical check",
            adapt(
                chemical_check,
                fields=("substance", "result", "unit"),
                negative=lambda r: r["verdict"] != "pass",
            ),
            (req("substance"), req("result"), opt("unit", "mg/kg")),
            help="judge a lab result against the active chemical restriction",
        ),
        query(
            "style composition-label",
            adapt(
                composition_label,
                table="styles",
                fields=("components", "origin", "care"),
                negative=lambda r: r["verdict"] != "printable",
            ),
            (KEY, req("components"), req("origin"), opt("care")),
            help="validate fibre composition, origin and care symbols",
        ),
        query(
            "audit-finding capa-status",
            adapt(capa_status, table="audit_findings", date_field="as_of"),
            (KEY, AS_OF),
            help="CAPA progress and closability for one finding",
        ),
        query(
            "capa overdue",
            adapt(capa_overdue, date_field="as_of", negative=lambda r: r["verdict"] != "clear"),
            (AS_OF,),
            help="overdue CAPA actions across findings, worst first",
        ),
        quality(
            "audit-finding close",
            adapt(close_finding, actor=True),
            (KEY,),
            help="close a finding once every CAPA action is verified",
        ),
        query(
            "planning capacity",
            adapt(
                capacity_by_week,
                fields=("from_date", "weeks", "efficiency_bp", "working_days"),
                negative=lambda r: r["verdict"] != "within_capacity",
            ),
            (req("from_date"), num("weeks", 8), num("efficiency_bp", 8000), num("working_days", 5)),
            help="booked SMV load per ship week versus line capacity",
        ),
        query(
            "purchase-order tna-slack",
            adapt(
                tna_slack,
                table="purchase_orders",
                date_field="as_of",
                negative=lambda r: r["verdict"] == "late",
            ),
            (KEY, AS_OF),
            help="TNA critical-path slack to ship date",
        ),
        query(
            "purchase-order material-requirements",
            adapt(
                material_requirements,
                table="purchase_orders",
                negative=lambda r: r["verdict"] != "covered",
            ),
            (KEY,),
            help="BOM explosion netted against committed stock",
        ),
        production(
            "cut-plan start",
            adapt(start_cutting, actor=True),
            (KEY,),
            help="start cutting when committed fabric covers the lay",
        ),
        quality(
            "capa-action verify",
            adapt(verify_capa, actor=True),
            (KEY,),
            mutation=True,
            help="verify a done CAPA action with recorded evidence",
        ),
        query(
            "fabric shade-risk",
            adapt(
                shade_risk,
                fields=("required_m",),
                date_field="as_of",
                negative=lambda r: r["verdict"] == "risk_present",
            ),
            (AS_OF, opt("required_m", "1236")),
            help="shade lots too small or too old for the next lay",
        ),
    ]
