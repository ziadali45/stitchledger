"""Round-2 operation commands: grading, materials, cutting, balancing,
finishing and trade rows over the shared adapter."""

from __future__ import annotations

from stitchledger.command_types import Arg, Command, Context, num, opt, req
from stitchledger.commands_common import AS_OF, KEY, command_table, finance, ref, write
from stitchledger.domain_balancing import line_balance, skill_gaps, skill_matrix
from stitchledger.domain_capacity import capacity_by_week, material_requirements, tna_slack
from stitchledger.domain_compliance import (
    capa_overdue,
    capa_status,
    chemical_check,
    close_finding,
    composition_label,
    verify_capa,
)
from stitchledger.domain_continuity import (
    relaxation_board,
    reservation_continuity_board,
    roll_end_plan,
)
from stitchledger.domain_cutting import bundle_tickets, cut_shortage, lay_check, start_cutting
from stitchledger.domain_cutting_stock_board import cutting_stock_plan
from stitchledger.domain_finishing import (
    carton_ratio_plan,
    finishing_progress,
    link_shipment_cartons,
    shipment_cartons,
)
from stitchledger.domain_freight_quotes import freight_quote_board
from stitchledger.domain_grading import allocate_matrix, consumption_by_size, grade_chart
from stitchledger.domain_line_plans import line_rebalance_plan, overtime_plan
from stitchledger.domain_materials import (
    close_fabric_test,
    remnant_stock,
    return_remnant,
    roll_test_summary,
    shade_allocation,
    shade_risk,
)
from stitchledger.domain_packing import carton_weight_plan, container_load_plan, mixed_carton_plan
from stitchledger.domain_packing_integrity import packing_integrity_board
from stitchledger.domain_trade import buyer_scorecard, cost_variance, lc_schedule, move_lc_milestone
from stitchledger.domain_trade_risk import certificate_risk_board, lc_exposure_board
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
    return command_table(
        (
            "query",
            "style grade-chart",
            grade_chart,
            ("drift",),
            {"args": (KEY, opt("base_size", "M"))},
        ),
        (
            "query",
            "style consumption-by-size",
            consumption_by_size,
            {"args": (KEY, opt("base_size", "M"), req("base_consumption"))},
        ),
        write(
            "purchase-order matrix-allocate",
            _matrix_allocate,
            (KEY, req("colour"), req("ratios"), Arg("replace", kind="bool")),
            help="allocate PO quantity to sizes by ratio, exact total",
                ),
        ("fabric", "fabric-test verdict", close_fabric_test),
        ("query", "fabric-roll tests", roll_test_summary, ("fail",)),
        (
            "query",
            "fabric shade-plan",
            shade_allocation,
            {
            "args": (
            req("fabric_code"),
            req("colour"),
            req("required_m"),
            Arg("allow_mixed_shade", kind="bool"),
            ),
            "unless": "covered",
            },
        ),
        ("fabric", "remnant return", return_remnant),
        ("query", "remnant stock", remnant_stock),
        ("query", "cut-plan lay-check", lay_check, {"unless": "covered"}),
        ("query", "purchase-order bundle-tickets", bundle_tickets),
        ("query", "purchase-order cut-shortage", cut_shortage, {"unless": "complete"}),
        ("query", "style line-balance", line_balance),
        (
            "query",
            "style line-rebalance",
            line_rebalance_plan,
            {
            "args": (
            KEY,
            req("line_id"),
            req("target_hourly_output"),
            num("efficiency_bp", 8000),
            ),
            "unless": "staffed_for_target",
            },
        ),
        ("query", "sewing-line skill-matrix", skill_matrix),
        (
            "query",
            "sewing-line skill-gaps",
            skill_gaps,
            {"args": (KEY, req("style_id")), "unless": "staffed"},
        ),
        ("query", "sewing-line overtime-plan", overtime_plan),
        ("query", "purchase-order finishing-progress", finishing_progress),
        (
            "query",
            "purchase-order carton-plan",
            carton_ratio_plan,
            {"args": (KEY, req("ratio_spec"), num("pieces_per_carton")), "unless": "planned"},
        ),
        ("write", "shipment link-cartons", link_shipment_cartons),
        ("query", "shipment cartons", shipment_cartons, {"unless": "complete"}),
        ("production_read", "purchase-order mixed-carton-plan", mixed_carton_plan),
        (
            "production_read",
            "purchase-order carton-weight-plan",
            carton_weight_plan,
            ("overweight_present", "variance_present"),
        ),
        (
            "production_read",
            "purchase-order container-load-plan",
            container_load_plan,
            ("unweighed_present",),
        ),
        (
            "production_read",
            "planning packing-integrity",
            packing_integrity_board,
            ("integrity_issues",),
        ),
        ("query", "purchase-order lc-schedule", lc_schedule, ("overdue",)),
        ("finance", "lc exposure", lc_exposure_board, ("lc_overdue", "under_scheduled_present")),
        ("quality", "certificate risk-board", certificate_risk_board, ("expired_present",)),
        (
            "finance",
            "freight quote-board",
            freight_quote_board,
            ("stale_quotes_present", "lane_without_live_quote"),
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
        ("query", "purchase-order cost-variance", cost_variance, ("over_target",)),
        ("query", "buyer scorecard", buyer_scorecard, {"unless": "healthy"}),
        (
            "query",
            "chemical check",
            chemical_check,
            {"args": (req("substance"), req("result"), opt("unit", "mg/kg")), "unless": "pass"},
        ),
        (
            "query",
            "style composition-label",
            composition_label,
            {
            "args": (KEY, req("components"), req("origin"), opt("care")),
            "unless": "printable",
            },
        ),
        ("query", "audit-finding capa-status", capa_status),
        ("query", "capa overdue", capa_overdue, {"unless": "clear"}),
        ("quality", "audit-finding close", close_finding),
        (
            "query",
            "planning capacity",
            capacity_by_week,
            {
            "args": (
            req("from_date"),
            num("weeks", 8),
            num("efficiency_bp", 8000),
            num("working_days", 5),
            ),
            "unless": "within_capacity",
            },
        ),
        ("query", "purchase-order tna-slack", tna_slack, ("late",)),
        (
            "query",
            "purchase-order material-requirements",
            material_requirements,
            {"unless": "covered"},
        ),
        ("production", "cut-plan start", start_cutting),
        ("quality", "capa-action verify", verify_capa, {"mutation": True}),
        (
            "query",
            "fabric shade-risk",
            shade_risk,
            ("risk_present",),
            {"args": (AS_OF, opt("required_m", "1236"))},
        ),
        ("fabric_read", "fabric roll-end-plan", roll_end_plan, ("shortfall",)),
        (
            "fabric_read",
            "fabric cutting-stock-plan",
            cutting_stock_plan,
            ("shortfall", "fragmented_remnants"),
        ),
        (
            "fabric_read",
            "fabric reservation-continuity",
            reservation_continuity_board,
            ("multi_lot_present",),
        ),
        ("fabric_read", "fabric relaxation-board", relaxation_board, ("relaxing_present",)),
    )
