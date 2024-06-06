"""Round-2 operation commands: grading, materials, cutting, balancing,
finishing and trade rows over the shared adapter."""

from __future__ import annotations

from stitchledger.cli import Arg, Command, Context, num, opt, req
from stitchledger.commands_common import (
    AS_OF,
    KEY,
    adapt,
    domain_row,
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
            adapt(grade_chart, table="styles", negative=lambda r: r["verdict"] == "drift"),
            (KEY, opt("base_size", "M")),
            help="graded measurement chart with drift verdict",
        ),
        domain_row(
            query,
            "style consumption-by-size",
            consumption_by_size,
            (KEY, opt("base_size", "M"), req("base_consumption")),
            table="styles",
        ),
        write(
            "purchase-order matrix-allocate",
            _matrix_allocate,
            (KEY, req("colour"), req("ratios"), Arg("replace", kind="bool")),
            help="allocate PO quantity to sizes by ratio, exact total",
        ),
        domain_row(fabric, "fabric-test verdict", close_fabric_test, (KEY,)),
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
            adapt(shade_allocation, negative=lambda r: r["verdict"] != "covered"),
            (
                req("fabric_code"),
                req("colour"),
                req("required_m"),
                Arg("allow_mixed_shade", kind="bool"),
            ),
            help="plan roll coverage by shade lot without mixing shades",
        ),
        domain_row(fabric, "remnant return", return_remnant, (KEY, req("code"), req("metres"))),
        domain_row(query, "remnant stock", remnant_stock, (opt("colour"),)),
        query(
            "cut-plan lay-check",
            adapt(lay_check, table="cut_plans", negative=lambda r: r["verdict"] != "covered"),
            (KEY,),
            help="lay fabric demand versus fabric committed to the order",
        ),
        domain_row(
            query, "purchase-order bundle-tickets", bundle_tickets, (KEY,), table="purchase_orders"
        ),
        query(
            "purchase-order cut-shortage",
            adapt(
                cut_shortage, table="purchase_orders", negative=lambda r: r["verdict"] != "complete"
            ),
            (KEY,),
            help="ordered versus bundled pieces by colour and size",
        ),
        domain_row(
            query,
            "style line-balance",
            line_balance,
            (KEY, num("operators"), num("shift_minutes", 480), num("efficiency_bp", 10000)),
            table="styles",
        ),
        domain_row(query, "sewing-line skill-matrix", skill_matrix, (KEY,), table="sewing_lines"),
        query(
            "sewing-line skill-gaps",
            adapt(skill_gaps, table="sewing_lines", negative=lambda r: r["verdict"] != "staffed"),
            (KEY, req("style_id")),
            help="can active operators staff the style's graded operations",
        ),
        domain_row(
            query,
            "sewing-line overtime-plan",
            overtime_plan,
            (KEY, req("style_id"), num("extra_minutes"), num("efficiency_bp", 10000)),
            table="sewing_lines",
        ),
        domain_row(
            query,
            "purchase-order finishing-progress",
            finishing_progress,
            (KEY,),
            table="purchase_orders",
        ),
        query(
            "purchase-order carton-plan",
            adapt(
                carton_ratio_plan,
                table="purchase_orders",
                negative=lambda r: r["verdict"] != "planned",
            ),
            (KEY, req("ratio_spec"), num("pieces_per_carton")),
            help="cartons per size from matrix and ratio",
        ),
        domain_row(
            write, "shipment link-cartons", link_shipment_cartons, (KEY, req("carton_codes"))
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
                lc_schedule, table="purchase_orders", negative=lambda r: r["verdict"] == "overdue"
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
            adapt(buyer_scorecard, table="buyers", negative=lambda r: r["verdict"] != "healthy"),
            (KEY, AS_OF),
            help="orders, punctuality, payment and findings for a buyer",
        ),
        query(
            "chemical check",
            adapt(chemical_check, negative=lambda r: r["verdict"] != "pass"),
            (req("substance"), req("result"), opt("unit", "mg/kg")),
            help="judge a lab result against the active chemical restriction",
        ),
        query(
            "style composition-label",
            adapt(
                composition_label, table="styles", negative=lambda r: r["verdict"] != "printable"
            ),
            (KEY, req("components"), req("origin"), opt("care")),
            help="validate fibre composition, origin and care symbols",
        ),
        domain_row(
            query, "audit-finding capa-status", capa_status, (KEY, AS_OF), table="audit_findings"
        ),
        query(
            "capa overdue",
            adapt(capa_overdue, negative=lambda r: r["verdict"] != "clear"),
            (AS_OF,),
            help="overdue CAPA actions across findings, worst first",
        ),
        domain_row(quality, "audit-finding close", close_finding, (KEY,)),
        query(
            "planning capacity",
            adapt(capacity_by_week, negative=lambda r: r["verdict"] != "within_capacity"),
            (req("from_date"), num("weeks", 8), num("efficiency_bp", 8000), num("working_days", 5)),
            help="booked SMV load per ship week versus line capacity",
        ),
        query(
            "purchase-order tna-slack",
            adapt(tna_slack, table="purchase_orders", negative=lambda r: r["verdict"] == "late"),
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
        domain_row(production, "cut-plan start", start_cutting, (KEY,)),
        domain_row(quality, "capa-action verify", verify_capa, (KEY,), mutation=True),
        query(
            "fabric shade-risk",
            adapt(shade_risk, negative=lambda r: r["verdict"] == "risk_present"),
            (AS_OF, opt("required_m", "1236")),
            help="shade lots too small or too old for the next lay",
        ),
    ]
