"""Cross-entity operation commands bound to domain services."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from stitchledger import validate as v
from stitchledger.cli import Arg, Command, Context, Payload, bound, num, opt, req
from stitchledger.domain_balancing import line_balance, overtime_plan, skill_gaps, skill_matrix
from stitchledger.domain_cutting import bundle_tickets, cut_shortage, lay_check
from stitchledger.domain_fabric import (
    inspect_roll,
    issue_reservation,
    release_reservation,
    roll_position,
)
from stitchledger.domain_finance import buyer_exposure, invoice_ageing, pay_invoice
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
)
from stitchledger.domain_orders import (
    generate_tna,
    late_risk,
    operation_smv_total,
    po_matrix_check,
    style_cost_rollup,
    tna_status,
)
from stitchledger.domain_production import (
    cut_reconciliation,
    hourly_profile,
    line_efficiency,
    move_bundle,
    wip_by_stage,
)
from stitchledger.domain_quality import defect_pareto, record_result, shipment_release_check
from stitchledger.domain_trade import buyer_scorecard, cost_variance, lc_schedule, move_lc_milestone
from stitchledger.records import resolve_ref
from stitchledger.specs_ops import STAGES

# Permission-bound command rows.
fabric = bound("fabric", mutation=True)
finance = bound("finance")
production = bound("production", mutation=True)
quality = bound("quality")
query = bound("read")
write = bound("write", mutation=True)


def _ref(ctx: Context, table: str, values: dict[str, object]) -> int:
    """Resolve the --key argument (id or code) against one table."""
    return resolve_ref(ctx.db(), table, values["key"], "key")


def _as_of(values: dict[str, object]) -> date:
    return v.parse_date(values.get("as_of") or date.today().isoformat(), "as_of")


def _adapt(
    fn: Callable[..., Payload],
    *,
    table: str = "",
    actor: bool = False,
    fields: tuple[str, ...] = (),
    date_field: str = "",
    negative: Callable[[Payload], bool] | None = None,
) -> Callable[[Context, dict[str, object]], Payload | tuple[Payload, int]]:
    """Bind a domain function to the CLI: session, optional resolved key,
    declared value fields, actor and a negative-answer predicate. Domain
    commands are rows over this adapter, not hand-shaped handler copies."""

    def handler(ctx: Context, values: dict[str, object]) -> Payload | tuple[Payload, int]:
        args: list[object] = [ctx.db()]
        if table:
            args.append(_ref(ctx, table, values))
        elif "key" in values:
            args.append(values["key"])
        kwargs: dict[str, object] = {name: values[name] for name in fields}
        if date_field:
            kwargs[date_field] = _as_of(values)
        if actor:
            kwargs["actor"] = ctx.actor
        result = fn(*args, **kwargs)
        return (result, 1 if negative(result) else 0) if negative else result

    return handler


def _style_cost(ctx: Context, values: dict[str, object]) -> Payload:
    return style_cost_rollup(
        ctx.db(),
        _ref(ctx, "styles", values),
        labour_rate_cents_per_minute=values["labour_rate_cents_per_minute"],
        overhead_bp=1000 if values.get("overhead_bp") is None else values["overhead_bp"],
    )


def _defect_pareto(ctx: Context, values: dict[str, object]) -> Payload:
    po_key = values.get("po")
    po_id = resolve_ref(ctx.db(), "purchase_orders", po_key, "po") if po_key else None
    return defect_pareto(ctx.db(), po_id)


def _matrix_allocate(ctx: Context, values: dict[str, object]) -> Payload:
    return allocate_matrix(
        ctx.db(),
        _ref(ctx, "purchase_orders", values),
        colour=str(values["colour"]),
        ratio_spec=str(values["ratios"]),
        actor=ctx.actor,
        replace=bool(values["replace"]),
    )


KEY = Arg("key", required=True, help="id or code")
AS_OF = Arg("as_of", default="", help="ISO date, default today")


def domain_commands() -> list[Command]:
    return [
        fabric(
            "fabric-roll inspect",
            _adapt(
                inspect_roll,
                actor=True,
                fields=("inspected_m", "points", "length_yards", "width_inches"),
            ),
            (KEY, req("inspected_m"), num("points"), req("length_yards"), req("width_inches")),
            help="inspect a roll (four-point verdict)",
        ),
        query(
            "fabric-roll position",
            _adapt(roll_position, table="fabric_rolls"),
            (KEY,),
            help="inspected, held, issued and free metres",
        ),
        fabric(
            "reservation issue",
            _adapt(issue_reservation, actor=True),
            (KEY,),
            help="issue held fabric to cutting",
        ),
        fabric(
            "reservation release",
            _adapt(release_reservation, actor=True),
            (KEY,),
            help="release a held reservation",
        ),
        quality(
            "inspection result",
            _adapt(
                record_result, actor=True, fields=("defects_found", "inspector", "inspected_date")
            ),
            (KEY, num("defects_found"), req("inspector"), req("inspected_date")),
            help="close inspection with AQL verdict",
        ),
        query(
            "purchase-order matrix-check",
            _adapt(po_matrix_check, table="purchase_orders", negative=lambda r: not r["balanced"]),
            (KEY,),
            help="size matrix versus PO quantity",
        ),
        finance(
            "style cost",
            _style_cost,
            (KEY, num("labour_rate_cents_per_minute"), num("overhead_bp", 1000)),
            help="BOM plus labour style cost rollup",
        ),
        query(
            "style bulletin",
            _adapt(operation_smv_total, table="styles"),
            (KEY,),
            help="operation bulletin SMV versus header",
        ),
        write(
            "purchase-order tna-generate",
            _adapt(generate_tna, table="purchase_orders", actor=True, fields=("weekend",)),
            (KEY, opt("weekend", "sat,sun")),
            help="generate TNA calendar from ship date",
        ),
        query(
            "purchase-order tna-status",
            _adapt(
                tna_status,
                table="purchase_orders",
                date_field="as_of",
                negative=lambda r: r["verdict"] == "late",
            ),
            (KEY, AS_OF),
            help="TNA progress and overdue tasks",
        ),
        query(
            "purchase-order late-risk",
            _adapt(late_risk, date_field="as_of"),
            (AS_OF,),
            help="open orders due soon or overdue",
        ),
        production(
            "bundle move",
            _adapt(move_bundle, actor=True, fields=("to_stage",)),
            (KEY, Arg("to_stage", required=True, choices=STAGES)),
            help="advance a bundle one stage",
        ),
        query("bundle wip", _adapt(wip_by_stage), help="work in progress by stage"),
        query(
            "sewing-line efficiency",
            _adapt(line_efficiency, table="sewing_lines", date_field="entry_date"),
            (KEY, AS_OF),
            help="line-day efficiency and DHU",
        ),
        query(
            "sewing-line hourly",
            _adapt(hourly_profile, table="sewing_lines", date_field="entry_date"),
            (KEY, AS_OF),
            help="hourly production profile",
        ),
        query(
            "purchase-order reconciliation",
            _adapt(cut_reconciliation, table="purchase_orders"),
            (KEY,),
            help="ordered, planned, bundled, packed, shipped",
        ),
        quality(
            "purchase-order release-check",
            _adapt(
                shipment_release_check,
                table="purchase_orders",
                negative=lambda r: not r["releasable"],
            ),
            (KEY,),
            help="AQL shipment release guard",
        ),
        quality("defect pareto", _defect_pareto, (opt("po"),), help="defect Pareto by code"),
        finance(
            "invoice pay",
            _adapt(pay_invoice, actor=True, fields=("amount",)),
            (KEY, Arg("amount", required=True, help="USD amount, e.g. 120.50")),
            mutation=True,
            help="record an invoice payment",
        ),
        query(
            "style grade-chart",
            _adapt(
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
            _adapt(consumption_by_size, table="styles", fields=("base_size", "base_consumption")),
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
            _adapt(close_fabric_test, actor=True),
            (KEY,),
            help="close a fabric test with its derived verdict",
        ),
        query(
            "fabric-roll tests",
            _adapt(
                roll_test_summary, table="fabric_rolls", negative=lambda r: r["verdict"] == "fail"
            ),
            (KEY,),
            help="latest closed test verdict per kind for a roll",
        ),
        query(
            "fabric shade-plan",
            _adapt(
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
            _adapt(return_remnant, actor=True, fields=("code", "metres")),
            (KEY, req("code"), req("metres")),
            help="return cut remnants from an issued roll to stock",
        ),
        query(
            "remnant stock",
            _adapt(remnant_stock, fields=("colour",)),
            (opt("colour"),),
            help="available remnant metres by colour and shade lot",
        ),
        query(
            "cut-plan lay-check",
            _adapt(lay_check, table="cut_plans", negative=lambda r: r["verdict"] != "covered"),
            (KEY,),
            help="lay fabric demand versus fabric committed to the order",
        ),
        query(
            "purchase-order bundle-tickets",
            _adapt(bundle_tickets, table="purchase_orders"),
            (KEY,),
            help="deterministic bundle ticket list for an order",
        ),
        query(
            "purchase-order cut-shortage",
            _adapt(
                cut_shortage, table="purchase_orders", negative=lambda r: r["verdict"] != "complete"
            ),
            (KEY,),
            help="ordered versus bundled pieces by colour and size",
        ),
        query(
            "style line-balance",
            _adapt(
                line_balance, table="styles", fields=("operators", "shift_minutes", "efficiency_bp")
            ),
            (KEY, num("operators"), num("shift_minutes", 480), num("efficiency_bp", 10000)),
            help="operator allocation across operations with bottleneck pitch",
        ),
        query(
            "sewing-line skill-matrix",
            _adapt(skill_matrix, table="sewing_lines"),
            (KEY,),
            help="operator headcount and efficiency by skill grade",
        ),
        query(
            "sewing-line skill-gaps",
            _adapt(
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
            _adapt(
                overtime_plan,
                table="sewing_lines",
                fields=("style_id", "extra_minutes", "efficiency_bp"),
            ),
            (KEY, req("style_id"), num("extra_minutes"), num("efficiency_bp", 10000)),
            help="extra pieces from overtime minutes at balanced pitch",
        ),
        query(
            "purchase-order finishing-progress",
            _adapt(finishing_progress, table="purchase_orders"),
            (KEY,),
            help="per-process finishing quantities against the order",
        ),
        query(
            "purchase-order carton-plan",
            _adapt(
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
            _adapt(link_shipment_cartons, actor=True, fields=("carton_codes",)),
            (KEY, req("carton_codes")),
            help="link packed cartons to a shipment packing list",
        ),
        query(
            "shipment cartons",
            _adapt(
                shipment_cartons, table="shipments", negative=lambda r: r["verdict"] != "complete"
            ),
            (KEY,),
            help="packing list linked to a shipment",
        ),
        query(
            "purchase-order lc-schedule",
            _adapt(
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
            _adapt(
                cost_variance,
                table="purchase_orders",
                negative=lambda r: r["verdict"] == "over_target",
            ),
            (KEY,),
            help="actual cost versus target cost and margin",
        ),
        query(
            "buyer scorecard",
            _adapt(
                buyer_scorecard,
                table="buyers",
                date_field="as_of",
                negative=lambda r: r["verdict"] != "healthy",
            ),
            (KEY, AS_OF),
            help="orders, punctuality, payment and findings for a buyer",
        ),
        finance(
            "invoice ageing",
            _adapt(invoice_ageing, date_field="as_of"),
            (AS_OF,),
            help="receivables ageing buckets",
        ),
        finance(
            "buyer exposure",
            _adapt(buyer_exposure, table="buyers"),
            (KEY,),
            help="open orders plus outstanding invoices",
        ),
    ]
