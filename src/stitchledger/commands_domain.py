"""Cross-entity operation commands bound to domain services."""

from __future__ import annotations

from stitchledger.cli import Arg, Command, Context, num, opt, opt_num, req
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
from stitchledger.domain_fabric import (
    inspect_roll,
    issue_reservation,
    release_reservation,
    roll_position,
)
from stitchledger.domain_finance import buyer_exposure, invoice_ageing, pay_invoice
from stitchledger.domain_orders import (
    close_order,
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
from stitchledger.records import resolve_ref
from stitchledger.render import Payload
from stitchledger.specs_ops import STAGES


def _overhead_bp(ctx: Context, values: dict[str, object]) -> object:
    if values.get("overhead_bp") is not None:
        return values["overhead_bp"]
    return int(ctx.db().get_setting("overhead_bp_default") or "1000")


def _style_cost(ctx: Context, values: dict[str, object]) -> Payload:
    return style_cost_rollup(
        ctx.db(),
        ref(ctx, "styles", values),
        labour_rate_cents_per_minute=values["labour_rate_cents_per_minute"],
        overhead_bp=_overhead_bp(ctx, values),
    )


def _defect_pareto(ctx: Context, values: dict[str, object]) -> Payload:
    po_key = values.get("po")
    po_id = resolve_ref(ctx.db(), "purchase_orders", po_key, "po") if po_key else None
    return defect_pareto(ctx.db(), po_id)


def domain_commands() -> list[Command]:
    return [
        domain_row(
            fabric,
            "fabric-roll inspect",
            inspect_roll,
            (KEY, req("inspected_m"), num("points"), req("length_yards"), req("width_inches")),
        ),
        domain_row(query, "fabric-roll position", roll_position, (KEY,), table="fabric_rolls"),
        domain_row(fabric, "reservation issue", issue_reservation, (KEY,)),
        domain_row(fabric, "reservation release", release_reservation, (KEY,)),
        domain_row(
            quality,
            "inspection result",
            record_result,
            (KEY, num("defects_found"), req("inspector"), req("inspected_date")),
        ),
        query(
            "purchase-order matrix-check",
            adapt(po_matrix_check, table="purchase_orders", negative=lambda r: not r["balanced"]),
            (KEY,),
            help="size matrix versus PO quantity",
        ),
        finance(
            "style cost",
            _style_cost,
            (KEY, num("labour_rate_cents_per_minute"), opt_num("overhead_bp")),
            help="BOM plus labour style cost rollup",
        ),
        domain_row(query, "style bulletin", operation_smv_total, (KEY,), table="styles"),
        domain_row(
            write,
            "purchase-order tna-generate",
            generate_tna,
            (KEY, opt("weekend", "sat,sun")),
            table="purchase_orders",
        ),
        query(
            "purchase-order tna-status",
            adapt(tna_status, table="purchase_orders", negative=lambda r: r["verdict"] == "late"),
            (KEY, AS_OF),
            help="TNA progress and overdue tasks",
        ),
        domain_row(query, "purchase-order late-risk", late_risk, (AS_OF,)),
        domain_row(
            production,
            "bundle move",
            move_bundle,
            (KEY, Arg("to_stage", required=True, choices=STAGES)),
        ),
        query("bundle wip", adapt(wip_by_stage), help="work in progress by stage"),
        domain_row(
            query, "sewing-line efficiency", line_efficiency, (KEY, AS_OF), table="sewing_lines"
        ),
        domain_row(query, "sewing-line hourly", hourly_profile, (KEY, AS_OF), table="sewing_lines"),
        domain_row(
            query,
            "purchase-order reconciliation",
            cut_reconciliation,
            (KEY,),
            table="purchase_orders",
        ),
        quality(
            "purchase-order release-check",
            adapt(
                shipment_release_check,
                table="purchase_orders",
                negative=lambda r: not r["releasable"],
            ),
            (KEY,),
            help="AQL shipment release guard",
        ),
        quality("defect pareto", _defect_pareto, (opt("po"),), help="defect Pareto by code"),
        domain_row(
            finance,
            "invoice pay",
            pay_invoice,
            (KEY, Arg("amount", required=True, help="USD amount, e.g. 120.50")),
            mutation=True,
        ),
        domain_row(finance, "invoice ageing", invoice_ageing, (AS_OF,)),
        domain_row(finance, "buyer exposure", buyer_exposure, (KEY,), table="buyers"),
        domain_row(
            write, "purchase-order close", close_order, (KEY, Arg("allow_uninvoiced", kind="bool"))
        ),
    ]
