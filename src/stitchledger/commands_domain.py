"""Cross-entity operation commands bound to domain services."""

from __future__ import annotations

from stitchledger.command_types import Arg, Command, Context, num, opt, opt_num
from stitchledger.commands_common import (
    KEY,
    adapt,
    command_table,
    finance_read,
    quality_read,
    query,
    query_rows,
    ref,
)
from stitchledger.domain_defect_forecast import defect_pareto_forecast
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
from stitchledger.domain_quality import record_result, shipment_release_check
from stitchledger.records import resolve_ref
from stitchledger.render import Payload
from stitchledger.specs_ops import STAGES


def _overhead_bp(ctx: Context, values: dict[str, object]) -> object:
    if values.get("overhead_bp") is not None:
        return values["overhead_bp"]
    return ctx.db().setting_int("overhead_bp_default", 1000)


def _style_cost(ctx: Context, values: dict[str, object]) -> Payload:
    return style_cost_rollup( ctx.db(),
        ref(ctx, "styles", values),
        labour_rate_cents_per_minute=values["labour_rate_cents_per_minute"],
        overhead_bp=_overhead_bp(ctx, values),
    )


def _defect_pareto(ctx: Context, values: dict[str, object]) -> Payload | tuple[Payload, int]:
    po_key = values.get("po")
    po_id = resolve_ref(ctx.db(), "purchase_orders", po_key, "po") if po_key else None
    result = defect_pareto_forecast(
        ctx.db(),
        po_id,
        mode=str(values["mode"]),
        as_of=str(values["as_of"]),
        bucket_days=int(str(values["bucket_days"])),
        buckets=int(str(values["buckets"])),
        horizon_buckets=int(str(values["horizon_buckets"])),
        dhu_limit=str(values["dhu_limit"]),
    )
    if result.get("verdict") in ("defect_risk", "defect_watch"):
        return result, 1
    return result


def domain_commands() -> list[Command]:
    return command_table( ("fabric", "fabric-roll inspect", inspect_roll),
        ("query", "fabric-roll position", roll_position),
        ("fabric", "reservation issue", issue_reservation),
        ("fabric", "reservation release", release_reservation),
        ("quality", "inspection result", record_result),
        query( "purchase-order matrix-check",
            adapt(po_matrix_check, table="purchase_orders", negative=lambda r: not r["balanced"]),
            (KEY,),
            help="size matrix versus PO quantity",
                ),
        finance_read(
            "style cost",
            _style_cost,
            (KEY, num("labour_rate_cents_per_minute"), opt_num("overhead_bp")),
            help="BOM plus labour style cost rollup",
                ),
        ("query", "style bulletin", operation_smv_total),
        ("write", "purchase-order tna-generate", generate_tna),
        ("query", "purchase-order tna-status", tna_status, ("late",)),
        ("query", "purchase-order late-risk", late_risk),
        (
            "production",
            "bundle move",
            move_bundle,
            {"args": (KEY, Arg("to_stage", required=True, choices=STAGES))},
        ),
        query_rows( ("bundle wip", wip_by_stage),
            ("sewing-line efficiency", line_efficiency),
            ("sewing-line hourly", hourly_profile),
            ("purchase-order reconciliation", cut_reconciliation),
        ),
        quality_read(
            "purchase-order release-check",
            adapt(
                shipment_release_check,
                table="purchase_orders",
                negative=lambda r: not r["releasable"],
            ),
            (KEY,),
            help="AQL shipment release guard",
                ),
        quality_read(
            "defect pareto",
            _defect_pareto,
            (
                opt("po"),
                opt("mode", default="pareto"),
                opt("as_of"),
                num("bucket_days", 7),
                num("buckets", 6),
                num("horizon_buckets", 3),
                opt("dhu_limit"),
            ),
            help="defect Pareto by code, or forecast mode with DHU trend",
        ),
        (
            "finance",
            "invoice pay",
            pay_invoice,
            {
            "args": (KEY, Arg("amount", required=True, help="USD amount, e.g. 120.50"))
            },
        ),
        ("finance_read", "invoice ageing", invoice_ageing),
        (
            "finance_read",
            "invoice dunning",
            invoice_dunning_board,
            ("shipment_hold_recommended", "escalation_present", "reminders_due"),
        ),
        ("finance_read", "buyer exposure", buyer_exposure),
        ("write", "purchase-order close", close_order),
    )
