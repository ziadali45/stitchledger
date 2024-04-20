"""Shared command-row plumbing: permission binders and the domain adapter.

Domain commands are declared rows over ``adapt``: session, optional
resolved key, declared value fields, actor and a negative-answer
predicate. New capability is a row here, not a hand-shaped handler.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from stitchledger import validate as v
from stitchledger.cli import Arg, Context, bound
from stitchledger.records import resolve_ref
from stitchledger.render import Payload

# Permission-bound command rows.
fabric = bound("fabric", mutation=True)
finance = bound("finance")
production = bound("production", mutation=True)
quality = bound("quality")
query = bound("read")
write = bound("write", mutation=True)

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

    def handler(ctx: Context, values: dict[str, object]) -> Payload | tuple[Payload, int]:
        args: list[object] = [ctx.db()]
        if table:
            args.append(ref(ctx, table, values))
        elif "key" in values:
            args.append(values["key"])
        kwargs: dict[str, object] = {name: values[name] for name in fields}
        if date_field:
            kwargs[date_field] = as_of(values)
        if actor:
            kwargs["actor"] = ctx.actor
        result = fn(*args, **kwargs)
        return (result, 1 if negative(result) else 0) if negative else result

    return handler
