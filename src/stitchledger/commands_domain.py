"""Cross-entity operation commands bound to domain services."""

from __future__ import annotations

from stitchledger.command_types import Arg, Command, Context, num, opt, opt_num
from stitchledger.commands_common import (
    KEY,
    adapt,
    fabric,
    fabric_rows,
    finance,
    finance_rows,
    production,
    quality,
    query,
    query_rows,
    ref,
    write,
)
from stitchledger.commands_common import domain_row as row
from stitchledger.domain_fabric import (
    inspect_roll,
    issue_reservation,
    release_reservation,
    roll_position,
)
from stitchledger.domain_finance import (
    buyer_exposure,
    invoice_ageing,
    invoice_dunning_board,
    pay_invoice,
)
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
        row(fabric, "fabric-roll inspect", inspect_roll),
        row(query, "fabric-roll position", roll_position),
        *fabric_rows(
            ("reservation issue", issue_reservation), ("reservation release", release_reservation)
        ),
        row(quality, "inspection result", record_result),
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
        row(query, "style bulletin", operation_smv_total),
        row(write, "purchase-order tna-generate", generate_tna),
        *query_rows(
            ("purchase-order tna-status", tna_status, ("late",)),
            ("purchase-order late-risk", late_risk),
        ),
        row(
            production,
            "bundle move",
            move_bundle,
            (KEY, Arg("to_stage", required=True, choices=STAGES)),
        ),
        *query_rows(
            ("bundle wip", wip_by_stage),
            ("sewing-line efficiency", line_efficiency),
            ("sewing-line hourly", hourly_profile),
            ("purchase-order reconciliation", cut_reconciliation),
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
        *finance_rows(
            (
                "invoice pay",
                pay_invoice,
                {
                    "args": (KEY, Arg("amount", required=True, help="USD amount, e.g. 120.50")),
                    "mutation": True,
                },
            ),
            ("invoice ageing", invoice_ageing),
            (
                "invoice dunning",
                invoice_dunning_board,
                ("shipment_hold_recommended", "escalation_present", "reminders_due"),
            ),
            ("buyer exposure", buyer_exposure),
        ),
        row(write, "purchase-order close", close_order),
    ]
