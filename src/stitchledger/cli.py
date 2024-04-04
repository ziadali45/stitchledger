"""Declarative CLI: command rows declare path, arguments and permission.

Handlers are thin: parse, call domain code, return a payload dict and an
exit code. Rendering (text or JSON), actor/permission checks, idempotency
replay and error mapping live here once, not per command.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

from stitchledger import __version__
from stitchledger.config import Settings
from stitchledger.errors import StitchError, refused, unusable
from stitchledger.observability import configure_logging, get_logger, init_sentry, record_command
from stitchledger.records import require_actor
from stitchledger.store import Session, now_iso

Payload = dict[str, object]
Handler = Callable[["Context", dict[str, object]], "Payload | tuple[Payload, int]"]


@dataclass(frozen=True)
class Arg:
    name: str
    kind: str = "text"
    required: bool = False
    default: object = None
    choices: tuple[str, ...] = ()
    help: str = ""

    @property
    def flag(self) -> str:
        return "--" + self.name.replace("_", "-")


def req(name: str, help: str = "") -> Arg:
    """Required text argument row."""
    return Arg(name, required=True, help=help)


def opt(name: str, default: str = "") -> Arg:
    """Optional text argument row with a declared default."""
    return Arg(name, default=default)


def num(name: str, default: int | None = None) -> Arg:
    """Integer argument row; no default means required."""
    return Arg(name, kind="int", required=default is None, default=default)


@dataclass(frozen=True)
class Command:
    path: tuple[str, ...]
    handler: Handler
    args: tuple[Arg, ...] = ()
    permission: str = "read"
    mutation: bool = False
    needs_db: bool = True
    needs_actor: bool = True
    help: str = ""

    @property
    def name(self) -> str:
        return " ".join(self.path)


def cmd(
    path: str,
    handler: Handler,
    args: tuple[Arg, ...] = (),
    *,
    permission: str = "read",
    mutation: bool = False,
    needs_db: bool = True,
    needs_actor: bool = True,
    help: str = "",
) -> Command:
    """Declared command row: space-separated path, handler, arguments."""
    return Command(
        path=tuple(path.split()),
        handler=handler,
        args=args,
        permission=permission,
        mutation=mutation,
        needs_db=needs_db,
        needs_actor=needs_actor,
        help=help,
    )


class CommandRow(Protocol):
    """A permission-bound command row constructor."""

    def __call__(
        self,
        path: str,
        handler: Handler,
        args: tuple[Arg, ...] = (),
        *,
        help: str = "",
        mutation: bool | None = None,
        needs_db: bool = True,
        needs_actor: bool = True,
    ) -> Command: ...


def bound(permission: str, *, mutation: bool = False) -> CommandRow:
    """Bind permission (and mutation) once for a table of command rows."""
    default_mutation = mutation

    def make(
        path: str,
        handler: Handler,
        args: tuple[Arg, ...] = (),
        *,
        help: str = "",
        mutation: bool | None = None,
        needs_db: bool = True,
        needs_actor: bool = True,
    ) -> Command:
        return cmd(
            path,
            handler,
            args,
            permission=permission,
            mutation=default_mutation if mutation is None else mutation,
            needs_db=needs_db,
            needs_actor=needs_actor,
            help=help,
        )

    return make


@dataclass
class Context:
    settings: Settings
    session: Session | None = None
    actor: str = ""

    def db(self) -> Session:
        if self.session is None:
            raise unusable("db_missing", "command requires a database")
        return self.session


@dataclass
class Registry:
    commands: list[Command] = field(default_factory=list)

    def add(self, command: Command) -> Command:
        self.commands.append(command)
        return command

    def extend(self, commands: Sequence[Command]) -> None:
        self.commands.extend(commands)


def _add_arguments(parser: argparse.ArgumentParser, command: Command) -> None:
    for arg in command.args:
        help_text = arg.help or arg.name
        if arg.kind == "bool":
            parser.add_argument(
                arg.flag, dest=arg.name, help=help_text, action="store_true", default=False
            )
        elif arg.kind == "int":
            parser.add_argument(
                arg.flag,
                dest=arg.name,
                help=help_text,
                type=int,
                default=arg.default,
                required=arg.required,
            )
        elif arg.choices:
            parser.add_argument(
                arg.flag,
                dest=arg.name,
                help=help_text,
                default=arg.default,
                required=arg.required,
                choices=list(arg.choices),
            )
        else:
            parser.add_argument(
                arg.flag, dest=arg.name, help=help_text, default=arg.default, required=arg.required
            )
    if command.needs_actor:
        parser.add_argument("--actor", required=True, help="acting user code")
    if command.mutation:
        parser.add_argument("--idempotency-key", default="", help="replay-safe request key")


def build_parser(commands: Sequence[Command]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stitchledger", description="Garment manufacturing operations: order to shipment."
    )
    parser.add_argument("--version", action="version", version=f"stitchledger {__version__}")
    parser.add_argument("--db", default=None, help="database path (default stitchledger.db)")
    parser.add_argument("--json", action="store_true", help="machine-readable JSON output")
    root = parser.add_subparsers(dest="_group")
    groups: dict[str, argparse._SubParsersAction[argparse.ArgumentParser]] = {}
    for command in commands:
        if len(command.path) == 1:
            leaf = root.add_parser(command.path[0], help=command.help or command.name)
        else:
            group_name = command.path[0]
            if group_name not in groups:
                group = root.add_parser(group_name, help=f"{group_name} commands")
                groups[group_name] = group.add_subparsers(dest="_leaf")
            leaf = groups[group_name].add_parser(
                " ".join(command.path[1:]), help=command.help or command.name
            )
        leaf.set_defaults(_command=command)
        _add_arguments(leaf, command)
    return parser


def _request_hash(command: Command, values: dict[str, object], actor: str) -> str:
    canonical = json.dumps(
        {"command": command.name, "actor": actor, "values": values}, sort_keys=True, default=str
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _idempotent(
    ctx: Context, command: Command, values: dict[str, object], key: str
) -> Payload | tuple[Payload, int] | None:
    """Return a replayed outcome, or None when this key is new.

    A pending reservation (empty outcome) means a previous attempt crashed
    mid-handler; replay is refused rather than double-applied.
    """
    session = ctx.db()
    digest = _request_hash(command, values, ctx.actor)
    with session.transaction():
        row = session.fetchone(
            "SELECT request_hash, outcome_json FROM idempotency_keys WHERE key = ?", (key,)
        )
        if row is not None:
            if row["request_hash"] != digest:
                raise refused(
                    "idempotency_conflict",
                    f"idempotency key {key!r} was used for a different request",
                )
            if not row["outcome_json"]:
                raise refused(
                    "idempotency_pending",
                    f"idempotency key {key!r} has a pending reservation; reconcile first",
                )
            outcome: Payload = json.loads(str(row["outcome_json"]))
            outcome["idempotent_replay"] = True
            return outcome
        session.execute(
            "INSERT INTO idempotency_keys(key, actor, command, request_hash, outcome_json,"
            " created_at) VALUES (?, ?, ?, ?, '', ?)",
            (key, ctx.actor, command.name, digest, now_iso()),
        )
    return None


def _complete_idempotent(ctx: Context, key: str, payload: Payload) -> None:
    session = ctx.db()
    stored = {name: value for name, value in payload.items() if name != "idempotent_replay"}
    with session.transaction():
        session.execute(
            "UPDATE idempotency_keys SET outcome_json = ? WHERE key = ?",
            (json.dumps(stored, default=str), key),
        )


def _release_idempotent(ctx: Context, key: str) -> None:
    session = ctx.db()
    with session.transaction():
        session.execute("DELETE FROM idempotency_keys WHERE key = ? AND outcome_json = ''", (key,))


def render_text(payload: Payload) -> str:
    lines: list[str] = []
    rows = payload.get("rows")
    for key, value in payload.items():
        if key == "rows":
            continue
        if isinstance(value, (dict, list)):
            lines.append(f"{key}: {json.dumps(value, default=str)}")
        else:
            lines.append(f"{key}: {value}")
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict):
                lines.append("  ".join(f"{k}={v}" for k, v in row.items()))
            else:
                lines.append(str(row))
    return "\n".join(lines)


def _emit(settings: Settings, payload: Payload, *, error: bool = False) -> None:
    stream = sys.stderr if error else sys.stdout
    if settings.json_output:
        print(json.dumps(payload, default=str, indent=2, sort_keys=True), file=stream)
    elif "metrics_text" in payload and not error:
        print(str(payload["metrics_text"]), end="", file=stream)
    else:
        print(render_text(payload), file=stream)


def _jsonable(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


_PARSER_CACHE: dict[int, argparse.ArgumentParser] = {}


def dispatch(commands: Sequence[Command], argv: Sequence[str]) -> int:
    # Building 150+ argparse subparsers per invocation dominates runtime;
    # the command table is immutable for a process, so cache its parser.
    parser = _PARSER_CACHE.get(id(commands))
    if parser is None:
        parser = build_parser(commands)
        _PARSER_CACHE[id(commands)] = parser
    try:
        args = parser.parse_args(list(argv))
    except SystemExit as exc:
        # argparse usage errors and --help/--version exit through here so
        # in-process callers see the same exit-code contract as the shell.
        return int(exc.code or 0)
    command: Command | None = getattr(args, "_command", None)
    if command is None:
        parser.print_help(sys.stderr)
        return 2
    settings = Settings.from_env(db=args.db, json_output=bool(args.json))
    configure_logging(settings.log_level)
    init_sentry(settings.sentry_dsn)
    values: dict[str, object] = {arg.name: getattr(args, arg.name) for arg in command.args}
    ctx = Context(settings=settings, actor=str(getattr(args, "actor", "") or ""))
    key = str(getattr(args, "idempotency_key", "") or "")
    try:
        if command.needs_db:
            creating = command.path == ("init",)
            ctx.session = Session.connect(settings.db_path, create=creating)
            if not creating and ctx.session.schema_version() == 0:
                raise unusable("db_not_initialised", "database has no schema; run init first")
        if command.needs_actor and command.path != ("init",):
            require_actor(ctx.db(), ctx.actor, command.permission)
        if key and command.mutation:
            replay = _idempotent(ctx, command, values, key)
            if replay is not None:
                payload, code = replay if isinstance(replay, tuple) else (replay, 0)
                _emit(settings, payload)
                record_command("replay")
                return code
        try:
            result = command.handler(ctx, values)
        except BaseException:
            if key and command.mutation:
                _release_idempotent(ctx, key)
            raise
        payload, code = result if isinstance(result, tuple) else (result, 0)
        payload = {str(k): _jsonable(v) for k, v in payload.items()}
        if key and command.mutation and code == 0:
            _complete_idempotent(ctx, key, payload)
        elif key and command.mutation:
            _release_idempotent(ctx, key)
        _emit(settings, payload)
        record_command("ok" if code == 0 else "negative")
        get_logger().info("command", command=command.name, outcome=code)
        return code
    except StitchError as exc:
        _emit(settings, exc.payload(), error=True)
        record_command("refused")
        return exc.exit_code
    except sqlite3.Error as exc:
        # Locked/corrupt/missing-table databases are an unusable
        # environment, not a crash: stable code, envelope, exit 2.
        _emit(settings, unusable("db_error", f"database error: {exc}").payload(), error=True)
        record_command("refused")
        return 2
    except OSError as exc:
        _emit(settings, unusable("io_error", f"file error: {exc}").payload(), error=True)
        record_command("refused")
        return 2
    except BrokenPipeError:
        return 0
    finally:
        if ctx.session is not None:
            ctx.session.close()


_ALL_COMMANDS: list[Command] | None = None


def all_commands() -> list[Command]:
    global _ALL_COMMANDS
    if _ALL_COMMANDS is not None:
        return _ALL_COMMANDS
    from stitchledger.commands_core import core_commands
    from stitchledger.commands_domain import domain_commands
    from stitchledger.commands_entities import entity_commands

    registry = Registry()
    registry.extend(core_commands())
    registry.extend(entity_commands())
    registry.extend(domain_commands())
    names = [command.name for command in registry.commands]
    if len(names) != len(set(names)):
        raise unusable("duplicate_command", "command table has duplicate paths")
    _ALL_COMMANDS = registry.commands
    return _ALL_COMMANDS


def main(argv: Sequence[str] | None = None) -> int:
    return dispatch(all_commands(), list(sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":
    raise SystemExit(main())
