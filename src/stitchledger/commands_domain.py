"""Cross-entity operation commands bound to domain services."""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.cli import Arg, Command, Context, Payload, bound, num, opt, req
from stitchledger.domain_fabric import (
    inspect_roll,
    issue_reservation,
    release_reservation,
    roll_position,
)
from stitchledger.domain_finance import buyer_exposure, invoice_ageing, pay_invoice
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
        overhead_bp=1000 if values.get("overhead_bp") is None else values["overhead_bp"],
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


def _invoice_ageing(ctx: Context, values: dict[str, object]) -> Payload:
    return invoice_ageing(ctx.db(), as_of=_as_of(values))


def _buyer_exposure(ctx: Context, values: dict[str, object]) -> Payload:
    return buyer_exposure(ctx.db(), _ref(ctx, "buyers", values))


def _grade_chart(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    result = grade_chart(ctx.db(), _ref(ctx, "styles", values), base_size=str(values["base_size"]))
    return result, 1 if result["verdict"] == "drift" else 0


def _consumption_by_size(ctx: Context, values: dict[str, object]) -> Payload:
    return consumption_by_size(
        ctx.db(),
        _ref(ctx, "styles", values),
        base_size=str(values["base_size"]),
        base_consumption=values["base_consumption"],
    )


def _matrix_allocate(ctx: Context, values: dict[str, object]) -> Payload:
    return allocate_matrix(
        ctx.db(),
        _ref(ctx, "purchase_orders", values),
        colour=str(values["colour"]),
        ratio_spec=str(values["ratios"]),
        actor=ctx.actor,
        replace=bool(values["replace"]),
    )


def _fabric_test_verdict(ctx: Context, values: dict[str, object]) -> Payload:
    return close_fabric_test(ctx.db(), values["key"], actor=ctx.actor)


def _roll_tests(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    result = roll_test_summary(ctx.db(), _ref(ctx, "fabric_rolls", values))
    return result, 1 if result["verdict"] == "fail" else 0


def _shade_plan(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    result = shade_allocation(
        ctx.db(),
        fabric_code=str(values["fabric_code"]),
        colour=str(values["colour"]),
        required_m=values["required_m"],
        allow_mixed_shade=bool(values["allow_mixed_shade"]),
    )
    return result, 0 if result["verdict"] == "covered" else 1


def _remnant_return(ctx: Context, values: dict[str, object]) -> Payload:
    return return_remnant(
        ctx.db(), values["key"], code=str(values["code"]), metres=values["metres"], actor=ctx.actor
    )


def _remnant_stock(ctx: Context, values: dict[str, object]) -> Payload:
    return remnant_stock(ctx.db(), colour=str(values.get("colour") or ""))


KEY = Arg("key", required=True, help="id or code")
AS_OF = Arg("as_of", default="", help="ISO date, default today")


def domain_commands() -> list[Command]:
    return [
        fabric(
            "fabric-roll inspect",
            _fabric_inspect,
            (KEY, req("inspected_m"), num("points"), req("length_yards"), req("width_inches")),
            help="inspect a roll (four-point verdict)",
        ),
        query(
            "fabric-roll position",
            _fabric_position,
            (KEY,),
            help="inspected, held, issued and free metres",
        ),
        fabric(
            "reservation issue", _reservation_issue, (KEY,), help="issue held fabric to cutting"
        ),
        fabric(
            "reservation release", _reservation_release, (KEY,), help="release a held reservation"
        ),
        quality(
            "inspection result",
            _inspection_result,
            (KEY, num("defects_found"), req("inspector"), req("inspected_date")),
            help="close inspection with AQL verdict",
        ),
        query(
            "purchase-order matrix-check", _po_matrix, (KEY,), help="size matrix versus PO quantity"
        ),
        finance(
            "style cost",
            _style_cost,
            (KEY, num("labour_rate_cents_per_minute"), num("overhead_bp", 1000)),
            help="BOM plus labour style cost rollup",
        ),
        query(
            "style bulletin", _style_bulletin, (KEY,), help="operation bulletin SMV versus header"
        ),
        write(
            "purchase-order tna-generate",
            _po_tna_generate,
            (KEY, opt("weekend", "sat,sun")),
            help="generate TNA calendar from ship date",
        ),
        query(
            "purchase-order tna-status",
            _po_tna_status,
            (KEY, AS_OF),
            help="TNA progress and overdue tasks",
        ),
        query(
            "purchase-order late-risk",
            _po_late_risk,
            (AS_OF,),
            help="open orders due soon or overdue",
        ),
        production(
            "bundle move",
            _bundle_move,
            (KEY, Arg("to_stage", required=True, choices=STAGES)),
            help="advance a bundle one stage",
        ),
        query("bundle wip", _wip, help="work in progress by stage"),
        query(
            "sewing-line efficiency",
            _line_efficiency,
            (KEY, AS_OF),
            help="line-day efficiency and DHU",
        ),
        query("sewing-line hourly", _line_hourly, (KEY, AS_OF), help="hourly production profile"),
        query(
            "purchase-order reconciliation",
            _po_reconciliation,
            (KEY,),
            help="ordered, planned, bundled, packed, shipped",
        ),
        quality(
            "purchase-order release-check",
            _po_release_check,
            (KEY,),
            help="AQL shipment release guard",
        ),
        quality("defect pareto", _defect_pareto, (opt("po"),), help="defect Pareto by code"),
        finance(
            "invoice pay",
            _invoice_pay,
            (KEY, Arg("amount", required=True, help="USD amount, e.g. 120.50")),
            mutation=True,
            help="record an invoice payment",
        ),
        query(
            "style grade-chart",
            _grade_chart,
            (KEY, opt("base_size", "M")),
            help="graded measurement chart with drift verdict",
        ),
        query(
            "style consumption-by-size",
            _consumption_by_size,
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
            _fabric_test_verdict,
            (KEY,),
            help="close a fabric test with its derived verdict",
        ),
        query(
            "fabric-roll tests",
            _roll_tests,
            (KEY,),
            help="latest closed test verdict per kind for a roll",
        ),
        query(
            "fabric shade-plan",
            _shade_plan,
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
            _remnant_return,
            (KEY, req("code"), req("metres")),
            help="return cut remnants from an issued roll to stock",
        ),
        query(
            "remnant stock",
            _remnant_stock,
            (opt("colour"),),
            help="available remnant metres by colour and shade lot",
        ),
        finance("invoice ageing", _invoice_ageing, (AS_OF,), help="receivables ageing buckets"),
        finance(
            "buyer exposure", _buyer_exposure, (KEY,), help="open orders plus outstanding invoices"
        ),
    ]
