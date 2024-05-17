"""Cross-entity operation commands bound to domain services."""

from __future__ import annotations

from stitchledger.cli import Arg, Command, Context, num, opt, opt_num, req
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
        fabric(
            "fabric-roll inspect",
            adapt(
                inspect_roll,
                actor=True,
                fields=("inspected_m", "points", "length_yards", "width_inches"),
            ),
            (KEY, req("inspected_m"), num("points"), req("length_yards"), req("width_inches")),
            help="inspect a roll (four-point verdict)",
        ),
        query(
            "fabric-roll position",
            adapt(roll_position, table="fabric_rolls"),
            (KEY,),
            help="inspected, held, issued and free metres",
        ),
        fabric(
            "reservation issue",
            adapt(issue_reservation, actor=True),
            (KEY,),
            help="issue held fabric to cutting",
        ),
        fabric(
            "reservation release",
            adapt(release_reservation, actor=True),
            (KEY,),
            help="release a held reservation",
        ),
        quality(
            "inspection result",
            adapt(
                record_result, actor=True, fields=("defects_found", "inspector", "inspected_date")
            ),
            (KEY, num("defects_found"), req("inspector"), req("inspected_date")),
            help="close inspection with AQL verdict",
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
        query(
            "style bulletin",
            adapt(operation_smv_total, table="styles"),
            (KEY,),
            help="operation bulletin SMV versus header",
        ),
        write(
            "purchase-order tna-generate",
            adapt(generate_tna, table="purchase_orders", actor=True, fields=("weekend",)),
            (KEY, opt("weekend", "sat,sun")),
            help="generate TNA calendar from ship date",
        ),
        query(
            "purchase-order tna-status",
            adapt(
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
            adapt(late_risk, date_field="as_of"),
            (AS_OF,),
            help="open orders due soon or overdue",
        ),
        production(
            "bundle move",
            adapt(move_bundle, actor=True, fields=("to_stage",)),
            (KEY, Arg("to_stage", required=True, choices=STAGES)),
            help="advance a bundle one stage",
        ),
        query("bundle wip", adapt(wip_by_stage), help="work in progress by stage"),
        query(
            "sewing-line efficiency",
            adapt(line_efficiency, table="sewing_lines", date_field="entry_date"),
            (KEY, AS_OF),
            help="line-day efficiency and DHU",
        ),
        query(
            "sewing-line hourly",
            adapt(hourly_profile, table="sewing_lines", date_field="entry_date"),
            (KEY, AS_OF),
            help="hourly production profile",
        ),
        query(
            "purchase-order reconciliation",
            adapt(cut_reconciliation, table="purchase_orders"),
            (KEY,),
            help="ordered, planned, bundled, packed, shipped",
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
        finance(
            "invoice pay",
            adapt(pay_invoice, actor=True, fields=("amount",)),
            (KEY, Arg("amount", required=True, help="USD amount, e.g. 120.50")),
            mutation=True,
            help="record an invoice payment",
        ),
        finance(
            "invoice ageing",
            adapt(invoice_ageing, date_field="as_of"),
            (AS_OF,),
            help="receivables ageing buckets",
        ),
        finance(
            "buyer exposure",
            adapt(buyer_exposure, table="buyers"),
            (KEY,),
            help="open orders plus outstanding invoices",
        ),
        write(
            "purchase-order close",
            adapt(close_order, actor=True, fields=("allow_uninvoiced",)),
            (KEY, Arg("allow_uninvoiced", kind="bool")),
            help="close a shipped order when pieces and invoices reconcile",
        ),
    ]
