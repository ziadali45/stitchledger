"""Cross-entity operation commands bound to domain services."""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.cli import Arg, Command, Context, Payload
from stitchledger.domain_fabric import (
    inspect_roll,
    issue_reservation,
    release_reservation,
    roll_position,
)
from stitchledger.domain_finance import buyer_exposure, create_shipment, invoice_ageing, pay_invoice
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
from stitchledger.records import resolve_ref
from stitchledger.specs_ops import STAGES


def _ref(ctx: Context, table: str, values: dict[str, object]) -> int:
    """Resolve the --key argument (id or code) against one table."""
    return resolve_ref(ctx.db(), table, values["key"], "key")


def _as_of(values: dict[str, object]) -> date:
    return v.parse_date(values.get("as_of") or date.today().isoformat(), "as_of")


def _fabric_inspect(ctx: Context, values: dict[str, object]) -> Payload:
    return inspect_roll(
        ctx.db(),
        values["key"],
        inspected_m=values["inspected_m"],
        points=values["points"],
        length_yards=values["length_yards"],
        width_inches=values["width_inches"],
        actor=ctx.actor,
    )


def _fabric_position(ctx: Context, values: dict[str, object]) -> Payload:
    return roll_position(ctx.db(), _ref(ctx, "fabric_rolls", values))


def _reservation_issue(ctx: Context, values: dict[str, object]) -> Payload:
    return issue_reservation(ctx.db(), values["key"], actor=ctx.actor)


def _reservation_release(ctx: Context, values: dict[str, object]) -> Payload:
    return release_reservation(ctx.db(), values["key"], actor=ctx.actor)


def _inspection_result(ctx: Context, values: dict[str, object]) -> Payload:
    return record_result(
        ctx.db(),
        values["key"],
        defects_found=values["defects_found"],
        inspector=str(values["inspector"]),
        inspected_date=values["inspected_date"],
        actor=ctx.actor,
    )


def _po_matrix(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    result = po_matrix_check(ctx.db(), _ref(ctx, "purchase_orders", values))
    return result, 0 if result["balanced"] else 1


def _style_cost(ctx: Context, values: dict[str, object]) -> Payload:
    return style_cost_rollup(
        ctx.db(),
        _ref(ctx, "styles", values),
        labour_rate_cents_per_minute=values["labour_rate_cents_per_minute"],
        overhead_bp=values.get("overhead_bp") or 1000,
    )


def _style_bulletin(ctx: Context, values: dict[str, object]) -> Payload:
    return operation_smv_total(ctx.db(), _ref(ctx, "styles", values))


def _po_tna_generate(ctx: Context, values: dict[str, object]) -> Payload:
    return generate_tna(
        ctx.db(),
        _ref(ctx, "purchase_orders", values),
        weekend=str(values.get("weekend") or "sat,sun"),
        actor=ctx.actor,
    )


def _po_tna_status(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    result = tna_status(ctx.db(), _ref(ctx, "purchase_orders", values), as_of=_as_of(values))
    return result, 1 if result["verdict"] == "late" else 0


def _po_late_risk(ctx: Context, values: dict[str, object]) -> Payload:
    return late_risk(ctx.db(), as_of=_as_of(values))


def _bundle_move(ctx: Context, values: dict[str, object]) -> Payload:
    return move_bundle(ctx.db(), values["key"], to_stage=str(values["to_stage"]), actor=ctx.actor)


def _wip(ctx: Context, values: dict[str, object]) -> Payload:
    return wip_by_stage(ctx.db())


def _line_efficiency(ctx: Context, values: dict[str, object]) -> Payload:
    return line_efficiency(ctx.db(), _ref(ctx, "sewing_lines", values), entry_date=_as_of(values))


def _line_hourly(ctx: Context, values: dict[str, object]) -> Payload:
    return hourly_profile(ctx.db(), _ref(ctx, "sewing_lines", values), entry_date=_as_of(values))


def _po_reconciliation(ctx: Context, values: dict[str, object]) -> Payload:
    return cut_reconciliation(ctx.db(), _ref(ctx, "purchase_orders", values))


def _po_release_check(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    result = shipment_release_check(ctx.db(), _ref(ctx, "purchase_orders", values))
    return result, 0 if result["releasable"] else 1


def _defect_pareto(ctx: Context, values: dict[str, object]) -> Payload:
    po_key = values.get("po")
    po_id = resolve_ref(ctx.db(), "purchase_orders", po_key, "po") if po_key else None
    return defect_pareto(ctx.db(), po_id)


def _invoice_pay(ctx: Context, values: dict[str, object]) -> Payload:
    return pay_invoice(ctx.db(), values["key"], amount=values["amount"], actor=ctx.actor)


def _shipment_create(ctx: Context, values: dict[str, object]) -> Payload:
    raw = {k: val for k, val in values.items() if val is not None}
    return create_shipment(ctx.db(), raw, actor=ctx.actor)


def _invoice_ageing(ctx: Context, values: dict[str, object]) -> Payload:
    return invoice_ageing(ctx.db(), as_of=_as_of(values))


def _buyer_exposure(ctx: Context, values: dict[str, object]) -> Payload:
    return buyer_exposure(ctx.db(), _ref(ctx, "buyers", values))


KEY = Arg("key", required=True, help="id or code")
AS_OF = Arg("as_of", default="", help="ISO date, default today")


def domain_commands() -> list[Command]:
    return [
        Command(
            ("fabric-roll", "inspect"),
            _fabric_inspect,
            args=(
                KEY,
                Arg("inspected_m", required=True),
                Arg("points", kind="int", required=True),
                Arg("length_yards", required=True),
                Arg("width_inches", required=True),
            ),
            permission="fabric",
            mutation=True,
            help="inspect a roll (four-point verdict)",
        ),
        Command(
            ("fabric-roll", "position"),
            _fabric_position,
            args=(KEY,),
            help="inspected, held, issued and free metres",
        ),
        Command(
            ("reservation", "issue"),
            _reservation_issue,
            args=(KEY,),
            permission="fabric",
            mutation=True,
            help="issue held fabric to cutting",
        ),
        Command(
            ("reservation", "release"),
            _reservation_release,
            args=(KEY,),
            permission="fabric",
            mutation=True,
            help="release a held reservation",
        ),
        Command(
            ("inspection", "result"),
            _inspection_result,
            args=(
                KEY,
                Arg("defects_found", kind="int", required=True),
                Arg("inspector", required=True),
                Arg("inspected_date", required=True),
            ),
            permission="quality",
            mutation=True,
            help="close inspection with AQL verdict",
        ),
        Command(
            ("purchase-order", "matrix-check"),
            _po_matrix,
            args=(KEY,),
            help="size matrix versus PO quantity",
        ),
        Command(
            ("style", "cost"),
            _style_cost,
            args=(
                KEY,
                Arg("labour_rate_cents_per_minute", kind="int", required=True),
                Arg("overhead_bp", kind="int", default=1000),
            ),
            permission="finance",
            help="BOM plus labour style cost rollup",
        ),
        Command(
            ("style", "bulletin"),
            _style_bulletin,
            args=(KEY,),
            help="operation bulletin SMV versus header",
        ),
        Command(
            ("purchase-order", "tna-generate"),
            _po_tna_generate,
            args=(KEY, Arg("weekend", default="sat,sun")),
            permission="write",
            mutation=True,
            help="generate TNA calendar from ship date",
        ),
        Command(
            ("purchase-order", "tna-status"),
            _po_tna_status,
            args=(KEY, AS_OF),
            help="TNA progress and overdue tasks",
        ),
        Command(
            ("purchase-order", "late-risk"),
            _po_late_risk,
            args=(AS_OF,),
            help="open orders due soon or overdue",
        ),
        Command(
            ("bundle", "move"),
            _bundle_move,
            args=(KEY, Arg("to_stage", required=True, choices=STAGES)),
            permission="production",
            mutation=True,
            help="advance a bundle one stage",
        ),
        Command(("bundle", "wip"), _wip, help="work in progress by stage"),
        Command(
            ("sewing-line", "efficiency"),
            _line_efficiency,
            args=(KEY, AS_OF),
            help="line-day efficiency and DHU",
        ),
        Command(
            ("sewing-line", "hourly"),
            _line_hourly,
            args=(KEY, AS_OF),
            help="hourly production profile",
        ),
        Command(
            ("purchase-order", "reconciliation"),
            _po_reconciliation,
            args=(KEY,),
            help="ordered, planned, bundled, packed, shipped",
        ),
        Command(
            ("purchase-order", "release-check"),
            _po_release_check,
            args=(KEY,),
            permission="quality",
            help="AQL shipment release guard",
        ),
        Command(
            ("defect", "pareto"),
            _defect_pareto,
            args=(Arg("po", default=""),),
            permission="quality",
            help="defect Pareto by code",
        ),
        Command(
            ("invoice", "pay"),
            _invoice_pay,
            args=(KEY, Arg("amount", required=True, help="USD amount, e.g. 120.50")),
            permission="finance",
            mutation=True,
            help="record an invoice payment",
        ),
        Command(
            ("shipment", "create-guarded"),
            _shipment_create,
            args=(
                Arg("code", required=True),
                Arg("po_id", required=True),
                Arg("ship_date", required=True),
                Arg("method", default="sea", choices=("sea", "air", "road", "rail", "courier")),
                Arg("quantity", kind="int", required=True),
                Arg("tracking_ref", default=""),
            ),
            permission="write",
            mutation=True,
            help="create shipment behind AQL and packed guards",
        ),
        Command(
            ("invoice", "ageing"),
            _invoice_ageing,
            args=(AS_OF,),
            permission="finance",
            help="receivables ageing buckets",
        ),
        Command(
            ("buyer", "exposure"),
            _buyer_exposure,
            args=(KEY,),
            permission="finance",
            help="open orders plus outstanding invoices",
        ),
    ]
