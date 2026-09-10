"""Bound command rows for every declared entity.

Create/list/show/update/transition are generated from specs so each entity
costs declaration rows, not a hand-shaped module. Domain commands that need
cross-entity rules live in ``commands_domain`` and call the same engine.
"""

from __future__ import annotations

from collections.abc import Callable

from stitchledger.command_types import Arg, Command, Context, Handler, num, opt, req
from stitchledger.commands_common import int_param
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
    return Arg( name, kind=kind,
        required=spec_field.required and not for_update and spec_field.default is None,
        choices=spec_field.choices,
        help=f"{entity.name} {name}",
    )


def _entity_command(
    entity: Entity, verb: str, handler: Handler, args: tuple[Arg, ...],
    permission: str, help: str, *, mutation: bool = False,
) -> Command:
    """One generated entity row; only verb, args and permission differ."""
    return Command(
        (entity.name, verb), handler, args=args, permission=permission,
        mutation=mutation, help=help,
    )


def _create(entity: Entity) -> Command:
    def handler(ctx: Context, values: dict[str, object]) -> Payload:
        raw = {k: v for k, v in values.items() if v is not None}
        domain_create = _CREATE_HANDLERS.get(entity.name)
        if domain_create is not None:
            return domain_create(ctx.db(), raw, actor=ctx.actor)
        return create_record(ctx.db(), entity, raw, actor=ctx.actor)

    # Guarded fields stay off generic create, except reservation whose
    # create is the domain command itself and takes them as inputs.
    guarded = () if entity.name == "reservation" else entity.guarded_fields
    hidden = {*guarded, entity.status_field}
    args = tuple(_field_arg(entity, name) for name in entity.field_names if name not in hidden)
    if entity.name == "inspection":
        args = (*args, opt("aql"))
    if entity.name == "barcode-assignment":
        args = (*args, req("upc_input"))
    return _entity_command(
        entity, "create", handler, args, entity.create_permission,
        f"create {entity.name} record", mutation=True,
    )


def _list(entity: Entity) -> Command:
    def handler(ctx: Context, values: dict[str, object]) -> Payload:
        return list_records( ctx.db(),
            entity,
            status=str(values.get("status") or ""),
            search=str(values.get("search") or ""),
            limit=int_param(values, "limit", 50),
            offset=int_param(values, "offset", 0),
        )

    args = [opt("search"), num("limit", 50), num("offset", 0)]
    if entity.status_field:
        args.insert(0, Arg("status", default="", choices=entity.statuses))
    return _entity_command(
        entity, "list", handler, tuple(args), entity.read_permission,
        f"list {entity.name} records",
    )


def _show(entity: Entity) -> Command:
    def handler(ctx: Context, values: dict[str, object]) -> Payload:
        return get_record(ctx.db(), entity, values["key"])

    return _entity_command(
        entity, "show", handler, (Arg("key", required=True, help="id or code"),),
        entity.read_permission, f"show one {entity.name} record",
    )


def _update(entity: Entity) -> Command:
    hidden = {"code", entity.status_field, *entity.guarded_fields}
    updatable = [name for name in entity.field_names if name not in hidden]

    def handler(ctx: Context, values: dict[str, object]) -> Payload:
        raw = {k: v for k, v in values.items() if k != "key" and v is not None}
        return update_record(ctx.db(), entity, values["key"], raw, actor=ctx.actor)

    return _entity_command(
        entity, "update", handler,
        (req("key"), *(_field_arg(entity, name, for_update=True) for name in updatable)),
        entity.create_permission, f"update {entity.name} record", mutation=True,
    )


def _transition(entity: Entity) -> Command:
    def handler(ctx: Context, values: dict[str, object]) -> Payload:
        # Reservation release/expiry must resync the roll status in the
        # same transaction; the generic transition would leave it stale.
        if entity.name == "reservation" and values["to"] == "expired":
            return expire_reservation(ctx.db(), values["key"], actor=ctx.actor)
        if entity.name == "reservation" and values["to"] == "released":
            return release_reservation(ctx.db(), values["key"], actor=ctx.actor)
        return transition_record(
            ctx.db(), entity, values["key"], str(values["to"]), actor=ctx.actor
        )

    return _entity_command(
        entity, "transition", handler,
        (
            req("key"),
            Arg(
                "to",
                required=True,
                choices=tuple(s for s in entity.statuses if s not in entity.guarded_transitions),
            ),
        ),
        entity.create_permission, f"move {entity.name} record to a new status",
        mutation=True,
    )


def entity_commands() -> list[Command]:
    commands: list[Command] = []
    for entity in ENTITIES:
        commands.extend([_create(entity), _list(entity), _show(entity), _update(entity)])
        if entity.transitions:
            commands.append(_transition(entity))
    return commands
