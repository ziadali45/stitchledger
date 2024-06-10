"""Shared command-row plumbing: permission binders and the domain adapter.

Domain commands are declared rows over ``adapt``: session, optional
resolved key, declared value fields, actor and a negative-answer
predicate. New capability is a row here, not a hand-shaped handler.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from inspect import signature

from stitchledger import validate as v
from stitchledger.cli import Arg, Command, CommandRow, Context, bound
from stitchledger.records import resolve_ref
from stitchledger.render import Payload

# Permission-bound command rows.
fabric = bound("fabric", mutation=True)
finance = bound("finance")
production = bound("production", mutation=True)
quality = bound("quality")
query = bound("read")
write = bound("write", mutation=True)
approve = bound("approve", mutation=True)

KEY = Arg("key", required=True, help="id or code")
AS_OF = Arg("as_of", default="", help="ISO date, default today")


def ref(ctx: Context, table: str, values: dict[str, object]) -> int:
    """Resolve the --key argument (id or code) against one table."""
    return resolve_ref(ctx.db(), table, values["key"], "key")


def as_of(values: dict[str, object]) -> date:
    return v.parse_date(values.get("as_of") or date.today().isoformat(), "as_of")


def adapt(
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

    # Declared fields/date/actor default to the domain function's own
    # signature: the row already declares the CLI arguments, so repeating
    # which of them the function takes is a second home for one fact.
    params = frozenset(signature(fn).parameters)
    value_fields = fields or tuple(
        name for name in params if name not in {"session", "actor", "as_of", "entry_date"}
    )
    derived_date = date_field or next(
        (name for name in ("as_of", "entry_date") if name in params), ""
    )
    wants_actor = actor or "actor" in params

    def handler(ctx: Context, values: dict[str, object]) -> Payload | tuple[Payload, int]:
        args: list[object] = [ctx.db()]
        if table:
            args.append(ref(ctx, table, values))
        elif "key" in values and "key" not in value_fields:
            args.append(values["key"])
        kwargs: dict[str, object] = {name: values[name] for name in value_fields if name in values}
        if derived_date:
            kwargs[derived_date] = as_of(values)
        if wants_actor:
            kwargs["actor"] = ctx.actor
        result = fn(*args, **kwargs)
        return (result, 1 if negative(result) else 0) if negative else result

    return handler


def domain_row(
    binder: CommandRow,
    name: str,
    fn: Callable[..., Payload],
    args: tuple[Arg, ...] = (),
    *,
    table: str = "",
    fields: tuple[str, ...] = (),
    date_field: str = "",
    actor: bool = False,
    negative: tuple[str, ...] = (),
    unless: str = "",
    help: str = "",
    mutation: bool | None = None,
    needs_db: bool = True,
    needs_actor: bool = True,
) -> Command:
    """One declared domain-command row over ``adapt``.

    ``negative`` names verdicts that answer exit 1; ``unless`` names
    the single verdict that answers exit 0. The row carries only what
    differs between commands — binder, path, function, arguments and
    verdict policy — instead of repeating the adapter scaffolding.
    """

    def predicate(result: Payload) -> bool:
        if unless:
            return result["verdict"] != unless
        return result["verdict"] in negative

    if not help:
        doc = (fn.__doc__ or "").strip()
        help = doc.splitlines()[0].rstrip(".") if doc else name
    handler = adapt(
        fn,
        table=table,
        fields=fields,
        date_field=date_field,
        actor=actor,
        negative=predicate if (unless or negative) else None,
    )
    return binder(
        name,
        handler,
        args,
        help=help,
        mutation=mutation,
        needs_db=needs_db,
        needs_actor=needs_actor,
    )
