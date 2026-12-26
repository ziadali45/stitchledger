"""Shared command-row plumbing: permission binders and the domain adapter.

Domain commands are declared rows over ``adapt``: session, optional
resolved key, declared value fields, actor and a negative-answer
predicate. New capability is a row here, not a hand-shaped handler.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from inspect import Parameter, signature

from stitchledger import validate as v
from stitchledger.command_types import Arg, Command, CommandOptions, CommandRow, Context, bound
from stitchledger.records import resolve_ref
from stitchledger.render import BoardResult, Payload, wrap_board_result
from stitchledger.specs import BY_NAME

# Permission-bound command rows.
fabric = bound("fabric", mutation=True)
finance = bound("finance", mutation=True)
production = bound("production", mutation=True)
quality = bound("quality", mutation=True)
# Read boards under a write permission: same permission, no mutation.
# The plain binder name is the mutating one, so a new finance or
# quality row is replay-safe by default and a read must say so.
production_read = bound("production")
fabric_read = bound("fabric")
finance_read = bound("finance")
quality_read = bound("quality")
query = bound("read")
write = bound("write", mutation=True)
approve = bound("approve", mutation=True)
admin = bound("admin", mutation=True)

KEY = Arg("key", required=True, help="id or code")
AS_OF = Arg("as_of", default="", help="ISO date, default today")


def ref(ctx: Context, table: str, values: dict[str, object]) -> int:
    """Resolve the --key argument (id or code) against one table."""
    return resolve_ref(ctx.db(), table, values["key"], "key")


def as_of(values: dict[str, object]) -> date:
    return v.parse_date(values.get("as_of") or date.today().isoformat(), "as_of")


def int_param(values: dict[str, object], name: str, default: int) -> int:
    """Integer flag read: an absent/None value takes the declared default."""
    return v.parse_int(default if values.get(name) is None else values[name], name)


def adapt(
    fn: Callable[..., BoardResult],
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
        result = wrap_board_result(fn(*args, **kwargs))
        return (result, 1 if negative(result) else 0) if negative else result

    return handler


def _derived_arg(param: Parameter) -> Arg:
    """One CLI argument from one domain-function parameter.

    The signature is the single home for name, kind and default:
    ``int`` becomes an integer flag, ``bool`` a switch, dates named
    ``as_of``/``entry_date`` default to today, everything else is
    required text unless the parameter declares a default. Choices
    and bespoke help cannot be derived; those rows declare ``args``
    explicitly.
    """
    if param.name in ("as_of", "entry_date"):
        # The CLI flag is always --as-of; adapt passes the parsed date
        # under whichever name the function declares.
        return Arg("as_of", default="", help="ISO date, default today")
    annotation = str(param.annotation).replace(" ", "")
    optional = annotation.endswith("|None") or annotation.startswith("None|")
    kind = annotation.removesuffix("|None").removeprefix("None|")
    has_default = param.default is not Parameter.empty
    default = param.default if has_default else None
    if kind == "bool":
        return Arg(param.name, kind="bool")
    if kind == "int":
        return Arg(
            param.name, kind="int", required=not has_default and not optional, default=default
        )
    return Arg(param.name, required=not has_default and not optional, default=default)


def _key_param(fn: Callable[..., BoardResult]) -> Parameter | None:
    """The key parameter: ``key``/``<thing>_key`` raw, or ``<entity>_id: int``."""
    params = [p for p in signature(fn).parameters.values() if p.name != "session"]
    if not params:
        return None
    first = params[0]
    if first.name == "key" or first.name.endswith("_key"):
        return first
    if first.name.endswith("_id") and str(first.annotation) == "int":
        return first
    return None


def _raw_key(param: Parameter) -> bool:
    return param.name == "key" or param.name.endswith("_key")


def derive_args(fn: Callable[..., BoardResult]) -> tuple[Arg, ...]:
    """CLI arguments derived from the domain function's signature."""
    derived: list[Arg] = []
    key = _key_param(fn)
    for param in signature(fn).parameters.values():
        if param.name in ("session", "actor"):
            continue
        if param.kind in (Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD):
            raise ValueError(f"{fn.__name__} takes *args/**kwargs; declare row args explicitly")
        derived.append(KEY if key is not None and param.name == key.name else _derived_arg(param))
    return tuple(derived)


def derive_table(name: str, fn: Callable[..., BoardResult]) -> str:
    """Table for a resolved ``<entity>_id`` key, from the command head.

    ``fabric-roll position`` over ``roll_position(session, roll_id)``
    resolves against ``fabric_rolls`` because the entity registry
    already owns that mapping. A raw ``key`` parameter, or a head
    that is not an entity, derives nothing.
    """
    key = _key_param(fn)
    if key is None or _raw_key(key):
        return ""
    entity = BY_NAME.get(name.split()[0])
    return entity.table if entity else ""


def domain_row(
    binder: CommandRow,
    name: str,
    fn: Callable[..., BoardResult],
    args: tuple[Arg, ...] | None = None,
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
    differs between commands — binder, path, function and verdict
    policy. Arguments and the resolved-key table derive from the
    function signature and entity registry unless declared explicitly
    (choices, bespoke help, or a head that is not an entity).
    """

    table = table or derive_table(name, fn)
    key = _key_param(fn)
    if key is not None and not _raw_key(key) and not table:
        raise ValueError(
            f"{name}: {fn.__name__} takes {key.name} but no table derives; declare table="
        )
    if args is None:
        args = derive_args(fn)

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
        negative=predicate if (unless or negative) else None,
    )
    options: CommandOptions = {"help": help, "needs_db": needs_db, "needs_actor": needs_actor}
    if mutation is not None:
        options["mutation"] = mutation
    return binder(name, handler, args, **options)


# One declared domain-command table entry: path and function, the
# negative-verdict tuple, and an options dict for the rare row that
# declares args/table/unless/help/mutation explicitly.
DomainRowEntry = (
    tuple[str, Callable[..., BoardResult]]
    | tuple[str, Callable[..., BoardResult], tuple[str, ...]]
    | tuple[str, Callable[..., BoardResult], dict[str, object]]
    | tuple[str, Callable[..., BoardResult], tuple[str, ...], dict[str, object]]
)


def domain_rows(binder: CommandRow, *entries: DomainRowEntry) -> list[Command]:
    """A table of domain-command rows sharing one permission binder.

    Command families declare boards in runs under one permission; the
    table states the binder once and each entry carries only path,
    function and verdict policy, instead of repeating the row shape
    per command. Entries build through :func:`domain_row`, so derived
    arguments, tables and help are identical to individual rows.
    """
    commands: list[Command] = []
    for entry in entries:
        name, fn = entry[0], entry[1]
        # Third element is the negative-verdict tuple, or the options
        # dict directly when the row has no negative verdicts.
        third = entry[2] if len(entry) > 2 else ()
        negative: tuple[str, ...] = third if isinstance(third, tuple) else ()
        options: dict[str, object] = (
            third if isinstance(third, dict) else entry[3] if len(entry) > 3 else {}
        )
        unknown = set(options) - {
            "args",
            "table",
            "fields",
            "date_field",
            "actor",
            "unless",
            "help",
            "mutation",
            "needs_db",
            "needs_actor",
        }
        if unknown:
            raise ValueError(f"{name}: unknown domain row option(s) {sorted(unknown)}")
        declared_args = options.get("args")
        declared_fields = options.get("fields", ())
        mutation_value = options.get("mutation")
        commands.append(
            domain_row(
                binder,
                name,
                fn,
                declared_args if isinstance(declared_args, tuple) else None,
                table=str(options.get("table", "")),
                fields=tuple(str(item) for item in declared_fields)
                if isinstance(declared_fields, tuple)
                else (),
                date_field=str(options.get("date_field", "")),
                actor=bool(options.get("actor", False)),
                negative=negative,
                unless=str(options.get("unless", "")),
                help=str(options.get("help", "")),
                mutation=mutation_value if isinstance(mutation_value, bool) else None,
                needs_db=bool(options.get("needs_db", True)),
                needs_actor=bool(options.get("needs_actor", True)),
            )
        )
    return commands


def _bound_rows(binder: CommandRow) -> Callable[..., list[Command]]:
    """Bind a permission once for a whole table of domain rows."""

    def rows(*entries: DomainRowEntry) -> list[Command]:
        return domain_rows(binder, *entries)

    return rows


# Permission-bound domain-row tables, mirroring the bound() row binders.
fabric_rows = _bound_rows(fabric)
finance_rows = _bound_rows(finance)
finance_read_rows = _bound_rows(finance_read)
production_rows = _bound_rows(production)
production_read_rows = _bound_rows(production_read)
fabric_read_rows = _bound_rows(fabric_read)
quality_rows = _bound_rows(quality)
quality_read_rows = _bound_rows(quality_read)
query_rows = _bound_rows(query)
write_rows = _bound_rows(write)
approve_rows = _bound_rows(approve)
admin_rows = _bound_rows(admin)


# One command table: each entry states its permission binder by name
# beside the path, so a family mixing binders is one declared table in
# command order instead of alternating binder blocks. A long run under
# one binder is a *_rows list entry spliced in place, and a raw binder
# call (a bespoke handler or explicit arguments) is a Command already
# and passes through in place.
_ROW_BINDERS: dict[str, Callable[..., list[Command]]] = {
    "admin": admin_rows,
    "approve": approve_rows,
    "fabric": fabric_rows,
    "fabric_read": fabric_read_rows,
    "finance": finance_rows,
    "finance_read": finance_read_rows,
    "production": production_rows,
    "production_read": production_read_rows,
    "quality": quality_rows,
    "quality_read": quality_read_rows,
    "query": query_rows,
    "write": write_rows,
}


def command_table(*entries: object) -> list[Command]:
    """Build one declared command table in entry order.

    A tuple entry is ``(binder, path, function, ...)`` with the same
    negative-verdict tuple and options dict a domain row carries;
    the binder name must be a declared permission binder, refused
    loudly at import rather than silently defaulting. A list entry
    (a ``*_rows`` binder call for a long run under one permission)
    splices its commands in place, so the run states its binder
    once without breaking the table's command order; a list holding
    anything but commands is refused loudly. A Command entry passes
    through unchanged.
    """
    commands: list[Command] = []
    for entry in entries:
        if isinstance(entry, Command):
            commands.append(entry)
            continue
        if isinstance(entry, list):
            if not all(isinstance(item, Command) for item in entry):
                raise ValueError(f"command table list entry must hold commands: {entry!r}")
            commands.extend(entry)
            continue
        if not isinstance(entry, tuple) or len(entry) < 3:
            raise ValueError(f"command table entry must state binder, path, function: {entry!r}")
        binder_name = entry[0]
        rows = _ROW_BINDERS.get(binder_name) if isinstance(binder_name, str) else None
        if rows is None:
            raise ValueError(f"unknown command binder {binder_name!r}")
        commands.extend(rows(entry[1:]))
    return commands
