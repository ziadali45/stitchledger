"""Round-2 operation commands: grading, materials, cutting, balancing,
finishing and trade rows over the shared adapter."""

from __future__ import annotations

from stitchledger.command_types import Arg, Command, Context, num, opt, req
from stitchledger.commands_common import (
    AS_OF,
    KEY,
    fabric,
    fabric_rows,
    finance,
    production,
    production_rows,
    quality,
    query,
    query_rows,
    ref,
    write,
)
from stitchledger.commands_common import domain_row as row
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
    return [
        *query_rows(
            ("style grade-chart", grade_chart, ("drift",), {"args": (KEY, opt("base_size", "M"))}),
            (
                "style consumption-by-size",
                consumption_by_size,
                {"args": (KEY, opt("base_size", "M"), req("base_consumption"))},
            ),
        ),
        write(
            "purchase-order matrix-allocate",
            _matrix_allocate,
            (KEY, req("colour"), req("ratios"), Arg("replace", kind="bool")),
            help="allocate PO quantity to sizes by ratio, exact total",
        ),
        row(fabric, "fabric-test verdict", close_fabric_test),
        *query_rows(
            ("fabric-roll tests", roll_test_summary, ("fail",)),
            (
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
        ),
        row(fabric, "remnant return", return_remnant),
        *query_rows(
            ("remnant stock", remnant_stock),
            ("cut-plan lay-check", lay_check, {"unless": "covered"}),
            ("purchase-order bundle-tickets", bundle_tickets),
            ("purchase-order cut-shortage", cut_shortage, {"unless": "complete"}),
            ("style line-balance", line_balance),
            (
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
            ("sewing-line skill-matrix", skill_matrix),
            (
                "sewing-line skill-gaps",
                skill_gaps,
                {"args": (KEY, req("style_id")), "unless": "staffed"},
            ),
            ("sewing-line overtime-plan", overtime_plan),
            ("purchase-order finishing-progress", finishing_progress),
            (
                "purchase-order carton-plan",
                carton_ratio_plan,
                {"args": (KEY, req("ratio_spec"), num("pieces_per_carton")), "unless": "planned"},
            ),
        ),
        row(write, "shipment link-cartons", link_shipment_cartons),
        row(query, "shipment cartons", shipment_cartons, unless="complete"),
        *production_rows(
            ("purchase-order mixed-carton-plan", mixed_carton_plan, {"mutation": False}),
            (
                "purchase-order carton-weight-plan",
                carton_weight_plan,
                ("overweight_present", "variance_present"),
                {"mutation": False},
            ),
            (
                "purchase-order container-load-plan",
                container_load_plan,
                ("unweighed_present",),
                {"mutation": False},
            ),
            (
                "planning packing-integrity",
                packing_integrity_board,
                ("integrity_issues",),
                {"mutation": False},
            ),
        ),
        row(query, "purchase-order lc-schedule", lc_schedule, negative=("overdue",)),
        row(
            finance,
            "lc exposure",
            lc_exposure_board,
            negative=("lc_overdue", "under_scheduled_present"),
        ),
        row(
            quality, "certificate risk-board", certificate_risk_board, negative=("expired_present",)
        ),
        row(
            finance,
            "freight quote-board",
            freight_quote_board,
            negative=("stale_quotes_present", "lane_without_live_quote"),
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
        *query_rows(
            ("purchase-order cost-variance", cost_variance, ("over_target",)),
            ("buyer scorecard", buyer_scorecard, {"unless": "healthy"}),
            (
                "chemical check",
                chemical_check,
                {"args": (req("substance"), req("result"), opt("unit", "mg/kg")), "unless": "pass"},
            ),
            (
                "style composition-label",
                composition_label,
                {
                    "args": (KEY, req("components"), req("origin"), opt("care")),
                    "unless": "printable",
                },
            ),
            ("audit-finding capa-status", capa_status),
            ("capa overdue", capa_overdue, {"unless": "clear"}),
        ),
        row(quality, "audit-finding close", close_finding),
        *query_rows(
            (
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
            ("purchase-order tna-slack", tna_slack, ("late",)),
            ("purchase-order material-requirements", material_requirements, {"unless": "covered"}),
        ),
        row(production, "cut-plan start", start_cutting),
        row(quality, "capa-action verify", verify_capa, mutation=True),
        row(
            query,
            "fabric shade-risk",
            shade_risk,
            (AS_OF, opt("required_m", "1236")),
            negative=("risk_present",),
        ),
        *fabric_rows(
            ("fabric roll-end-plan", roll_end_plan, ("shortfall",), {"mutation": False}),
            (
                "fabric cutting-stock-plan",
                cutting_stock_plan,
                ("shortfall", "fragmented_remnants"),
                {"mutation": False},
            ),
            (
                "fabric reservation-continuity",
                reservation_continuity_board,
                ("multi_lot_present",),
                {"mutation": False},
            ),
            (
                "fabric relaxation-board",
                relaxation_board,
                ("relaxing_present",),
                {"mutation": False},
            ),
        ),
    ]
