"""Round-2 operation commands: grading, materials, cutting, balancing,
finishing and trade rows over the shared adapter."""

from __future__ import annotations

from stitchledger.command_types import Arg, Command, Context, num, opt, req
from stitchledger.commands_common import (
    AS_OF,
    KEY,
    fabric,
    finance,
    production,
    quality,
    query,
    ref,
    write,
)
from stitchledger.commands_common import domain_row as row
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
from stitchledger.domain_continuity import (
    relaxation_board,
    reservation_continuity_board,
    roll_end_plan,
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
from stitchledger.domain_packing import carton_weight_plan, container_load_plan, mixed_carton_plan
from stitchledger.domain_trade import buyer_scorecard, cost_variance, lc_schedule, move_lc_milestone
from stitchledger.domain_trade_risk import (
    certificate_risk_board,
    freight_quote_board,
    lc_exposure_board,
)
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
        row(
            query,
            "style grade-chart",
            grade_chart,
            (KEY, opt("base_size", "M")),
            negative=("drift",),
        ),
        row(
            query,
            "style consumption-by-size",
            consumption_by_size,
            (KEY, opt("base_size", "M"), req("base_consumption")),
        ),
        write(
            "purchase-order matrix-allocate",
            _matrix_allocate,
            (KEY, req("colour"), req("ratios"), Arg("replace", kind="bool")),
            help="allocate PO quantity to sizes by ratio, exact total",
        ),
        row(fabric, "fabric-test verdict", close_fabric_test),
        row(query, "fabric-roll tests", roll_test_summary, negative=("fail",)),
        row(
            query,
            "fabric shade-plan",
            shade_allocation,
            (
                req("fabric_code"),
                req("colour"),
                req("required_m"),
                Arg("allow_mixed_shade", kind="bool"),
            ),
            unless="covered",
        ),
        row(fabric, "remnant return", return_remnant),
        row(query, "remnant stock", remnant_stock),
        row(query, "cut-plan lay-check", lay_check, unless="covered"),
        row(query, "purchase-order bundle-tickets", bundle_tickets),
        row(query, "purchase-order cut-shortage", cut_shortage, unless="complete"),
        row(query, "style line-balance", line_balance),
        row(query, "sewing-line skill-matrix", skill_matrix),
        row(query, "sewing-line skill-gaps", skill_gaps, (KEY, req("style_id")), unless="staffed"),
        row(query, "sewing-line overtime-plan", overtime_plan),
        row(query, "purchase-order finishing-progress", finishing_progress),
        row(
            query,
            "purchase-order carton-plan",
            carton_ratio_plan,
            (KEY, req("ratio_spec"), num("pieces_per_carton")),
            unless="planned",
        ),
        row(write, "shipment link-cartons", link_shipment_cartons),
        row(query, "shipment cartons", shipment_cartons, unless="complete"),
        row(production, "purchase-order mixed-carton-plan", mixed_carton_plan, mutation=False),
        row(
            production,
            "purchase-order carton-weight-plan",
            carton_weight_plan,
            negative=("overweight_present", "variance_present"),
            mutation=False,
        ),
        row(
            production,
            "purchase-order container-load-plan",
            container_load_plan,
            negative=("unweighed_present",),
            mutation=False,
        ),
        row(query, "purchase-order lc-schedule", lc_schedule, negative=("overdue",)),
        row(
            finance,
            "lc exposure",
            lc_exposure_board,
            negative=("lc_overdue", "under_scheduled_present"),
            mutation=False,
        ),
        row(
            quality,
            "certificate risk-board",
            certificate_risk_board,
            negative=("expired_present",),
            mutation=False,
        ),
        row(
            finance,
            "freight quote-board",
            freight_quote_board,
            negative=("stale_quotes_present", "lane_without_live_quote"),
            mutation=False,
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
        row(query, "purchase-order cost-variance", cost_variance, negative=("over_target",)),
        row(query, "buyer scorecard", buyer_scorecard, unless="healthy"),
        row(
            query,
            "chemical check",
            chemical_check,
            (req("substance"), req("result"), opt("unit", "mg/kg")),
            unless="pass",
        ),
        row(
            query,
            "style composition-label",
            composition_label,
            (KEY, req("components"), req("origin"), opt("care")),
            unless="printable",
        ),
        row(query, "audit-finding capa-status", capa_status),
        row(query, "capa overdue", capa_overdue, unless="clear"),
        row(quality, "audit-finding close", close_finding),
        row(
            query,
            "planning capacity",
            capacity_by_week,
            (req("from_date"), num("weeks", 8), num("efficiency_bp", 8000), num("working_days", 5)),
            unless="within_capacity",
        ),
        row(query, "purchase-order tna-slack", tna_slack, negative=("late",)),
        row(query, "purchase-order material-requirements", material_requirements, unless="covered"),
        row(production, "cut-plan start", start_cutting),
        row(quality, "capa-action verify", verify_capa, mutation=True),
        row(
            query,
            "fabric shade-risk",
            shade_risk,
            (AS_OF, opt("required_m", "1236")),
            negative=("risk_present",),
        ),
        row(fabric, "fabric roll-end-plan", roll_end_plan, negative=("shortfall",), mutation=False),
        row(
            fabric,
            "fabric reservation-continuity",
            reservation_continuity_board,
            negative=("multi_lot_present",),
            mutation=False,
        ),
        row(
            fabric,
            "fabric relaxation-board",
            relaxation_board,
            negative=("relaxing_present",),
            mutation=False,
        ),
    ]
