"""Bound command rows for every declared entity.

Create/list/show/update/transition are generated from specs so each entity
costs declaration rows, not a hand-shaped module. Domain commands that need
cross-entity rules live in ``commands_domain`` and call the same engine.
"""

from __future__ import annotations

from collections.abc import Callable

from stitchledger.command_types import Arg, Command, Context, num, opt, req
from stitchledger.commands_common import KEY, int_param
from stitchledger.domain_amendments import propose_amendment
from stitchledger.domain_certification import issue_certification
from stitchledger.domain_energy import record_reading
from stitchledger.domain_fabric import expire_reservation, release_reservation, reserve_fabric
from stitchledger.domain_finance import create_shipment
from stitchledger.domain_incentives import create_payout
from stitchledger.domain_labels import allocate_labels, register_upc
from stitchledger.domain_penalty import create_accrual, issue_debit_note
from stitchledger.domain_quality import open_inspection
from stitchledger.domain_samples import create_cut_plan, submit_sample
from stitchledger.domain_scheduling import book_shipment
from stitchledger.domain_trade import create_lc_milestone
from stitchledger.domain_washing import plan_wash
from stitchledger.errors import fail
from stitchledger.records import (
    create_record,
    get_record,
    list_records,
    transition_record,
    update_record,
)
from stitchledger.render import Payload
from stitchledger.spec_types import Entity
from stitchledger.specs import ENTITIES

# Entities whose create carries cross-entity rules dispatch to a domain
# handler with the same (session, raw fields, actor) shape; every other
# entity uses the generic record create.
_CREATE_HANDLERS: dict[str, Callable[..., Payload]] = {
    "barcode-assignment": register_upc,
    "cut-plan": create_cut_plan,
    "debit-note": issue_debit_note,
    "incentive-payout": create_payout,
    "inspection": open_inspection,
    "label-batch": allocate_labels,
    "lc-milestone": create_lc_milestone,
    "meter-reading": record_reading,
    "operator-certification": issue_certification,
    "order-amendment": propose_amendment,
    "penalty-accrual": create_accrual,
    "reservation": reserve_fabric,
    "sample": submit_sample,
    "shipment": create_shipment,
    "shipment-booking": book_shipment,
    "wash-batch": plan_wash,
}


def _field_arg(entity: Entity, name: str, *, for_update: bool = False) -> Arg:
    spec_field = entity.field(name)
    if spec_field is None:
        fail("unknown_field", f"{entity.name} has no field {name!r}", field=name)
    kind = "int" if spec_field.kind in {"int", "pos_int", "nonneg_int", "bp"} else "text"
    return Arg(
        name,
        kind=kind,
        required=spec_field.required and not for_update and spec_field.default is None,
        choices=spec_field.choices,
        help=f"{entity.name} {name}",
    )


# One verb body per generated command: entity, context and values in,
# payload out. The verb table in entity_commands binds each body to
# its arguments, permission, help and mutation flag, so the handler
# closure and Command row are built once, not per verb.
Body = Callable[[Entity, Context, dict[str, object]], Payload]


def _create_body(entity: Entity, ctx: Context, values: dict[str, object]) -> Payload:
    raw = {k: v for k, v in values.items() if v is not None}
    domain_create = _CREATE_HANDLERS.get(entity.name)
    if domain_create is not None:
        return domain_create(ctx.db(), raw, actor=ctx.actor)
    return create_record(ctx.db(), entity, raw, actor=ctx.actor)


def _list_body(entity: Entity, ctx: Context, values: dict[str, object]) -> Payload:
    return list_records(
        ctx.db(),
        entity,
        status=str(values.get("status") or ""),
        search=str(values.get("search") or ""),
        limit=int_param(values, "limit", 50),
        offset=int_param(values, "offset", 0),
    )


def _show_body(entity: Entity, ctx: Context, values: dict[str, object]) -> Payload:
    return get_record(ctx.db(), entity, values["key"])


def _update_body(entity: Entity, ctx: Context, values: dict[str, object]) -> Payload:
    raw = {k: v for k, v in values.items() if k != "key" and v is not None}
    return update_record(ctx.db(), entity, values["key"], raw, actor=ctx.actor)


def _transition_body(entity: Entity, ctx: Context, values: dict[str, object]) -> Payload:
    # Reservation release/expiry must resync the roll status in the
    # same transaction; the generic transition would leave it stale.
    if entity.name == "reservation" and values["to"] == "expired":
        return expire_reservation(ctx.db(), values["key"], actor=ctx.actor)
    if entity.name == "reservation" and values["to"] == "released":
        return release_reservation(ctx.db(), values["key"], actor=ctx.actor)
    return transition_record(ctx.db(), entity, values["key"], str(values["to"]), actor=ctx.actor)


def _create_args(entity: Entity) -> tuple[Arg, ...]:
    # Guarded fields stay off generic create, except reservation whose
    # create is the domain command itself and takes them as inputs.
    guarded = () if entity.name == "reservation" else entity.guarded_fields
    hidden = {*guarded, entity.status_field}
    args = tuple(_field_arg(entity, name) for name in entity.field_names if name not in hidden)
    if entity.name == "inspection":
        args = (*args, opt("aql"))
    if entity.name == "barcode-assignment":
        args = (*args, req("upc_input"))
    return args


def _list_args(entity: Entity) -> tuple[Arg, ...]:
    args = [opt("search"), num("limit", 50), num("offset", 0)]
    if entity.status_field:
        args.insert(0, Arg("status", default="", choices=entity.statuses))
    return tuple(args)


def _update_args(entity: Entity) -> tuple[Arg, ...]:
    hidden = {"code", entity.status_field, *entity.guarded_fields}
    updatable = [name for name in entity.field_names if name not in hidden]
    return (req("key"), *(_field_arg(entity, name, for_update=True) for name in updatable))


def _transition_args(entity: Entity) -> tuple[Arg, ...]:
    return (
        req("key"),
        Arg(
            "to",
            required=True,
            choices=tuple(s for s in entity.statuses if s not in entity.guarded_transitions),
        ),
    )


def _entity_command(
    entity: Entity,
    verb: str,
    body: Body,
    args: tuple[Arg, ...],
    permission: str,
    help: str,
    mutation: bool,
) -> Command:
    """One generated entity row from its verb-table entry."""

    def handler(ctx: Context, values: dict[str, object]) -> Payload:
        return body(entity, ctx, values)

    return Command(
        (entity.name, verb), handler, args=args, permission=permission, mutation=mutation, help=help
    )


def entity_commands() -> list[Command]:
    commands: list[Command] = []
    for entity in ENTITIES:
        # Verb rows: verb, body, arguments, permission, help, mutation.
        rows: tuple[tuple[str, Body, tuple[Arg, ...], str, str, bool], ...] = (
            (
                "create",
                _create_body,
                _create_args(entity),
                entity.create_permission,
                f"create {entity.name} record",
                True,
            ),
            (
                "list",
                _list_body,
                _list_args(entity),
                entity.read_permission,
                f"list {entity.name} records",
                False,
            ),
            (
                "show",
                _show_body,
                (KEY,),
                entity.read_permission,
                f"show one {entity.name} record",
                False,
            ),
            (
                "update",
                _update_body,
                _update_args(entity),
                entity.create_permission,
                f"update {entity.name} record",
                True,
            ),
        )
        if entity.transitions:
            rows += (
                (
                    "transition",
                    _transition_body,
                    _transition_args(entity),
                    entity.create_permission,
                    f"move {entity.name} record to a new status",
                    True,
                ),
            )
        commands.extend(_entity_command(entity, *row) for row in rows)
    return commands
