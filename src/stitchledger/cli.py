"""Declarative CLI: command rows declare path, arguments and permission.

Handlers are thin: parse, call domain code, return a payload dict and an
exit code. Rendering (text or JSON), actor/permission checks, idempotency
replay and error mapping live here once, not per command.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import sqlite3
import sys
from collections.abc import Sequence

from stitchledger import __version__
from stitchledger.command_types import (
    Arg,
    Command,
    CommandRow,
    Context,
    Handler,
    Registry,
    bound,
    cmd,
    num,
    opt,
    opt_num,
    req,
)

__all__ = [
    "Arg",
    "Command",
    "CommandRow",
    "Context",
    "Handler",
    "Registry",
    "all_commands",
    "bound",
    "build_parser",
    "cmd",
    "dispatch",
    "main",
    "num",
    "opt",
    "opt_num",
    "req",
]
from stitchledger.config import Settings
from stitchledger.errors import StitchError, fail, refuse, unusable
from stitchledger.migrations import LATEST_VERSION
from stitchledger.observability import configure_logging, get_logger, init_sentry, record_command
from stitchledger.records import require_actor
from stitchledger.render import Payload, emit, jsonable
from stitchledger.store import Session, now_iso


def _add_arguments(parser: argparse.ArgumentParser, command: Command) -> None:
    for arg in command.args:
        # One declared row per kind: a switch, an integer, a choice
        # list, or plain text; dest/help/default/required state once.
        options: dict[str, object] = {"dest": arg.name, "help": arg.help or arg.name}
        if arg.kind == "bool":
            options.update(action="store_true", default=False)
        elif arg.kind == "int":
            options.update(type=int, default=arg.default, required=arg.required)
        elif arg.choices:
            options.update(
                default=arg.default, required=arg.required, choices=list(arg.choices)
            )
        else:
            options.update(default=arg.default, required=arg.required)
        parser.add_argument(arg.flag, **options)  # type: ignore[arg-type]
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
        idempotent_row = session.fetchone(
            "SELECT request_hash, outcome_json FROM idempotency_keys WHERE key = ?", (key,)
        )
        if idempotent_row is not None:
            if idempotent_row["request_hash"] != digest:
                refuse(
                    "idempotency_conflict",
                    f"idempotency key {key!r} was used for a different request",
                )
            if not idempotent_row["outcome_json"]:
                refuse(
                    "idempotency_pending",
                    f"idempotency key {key!r} has a pending reservation; reconcile first",
                )
            outcome: Payload = json.loads(str(idempotent_row["outcome_json"]))
            # The stored envelope carries the original exit code under
            # a reserved key so a negative-but-mutating answer (bundle
            # partial, failed data-quality assertion) replays with the
            # same code instead of being re-applied or reported as ok.
            stored_code = outcome.pop("_exit_code", 0)
            outcome["idempotent_replay"] = True
            return outcome, stored_code if isinstance(stored_code, int) else 0
        session.execute(
            "INSERT INTO idempotency_keys(key, actor, command, request_hash, outcome_json,"
            " created_at) VALUES (?, ?, ?, ?, '', ?)",
            (key, ctx.actor, command.name, digest, now_iso()),
        )
    return None


def _idempotent_write(ctx: Context, sql: str, params: tuple[object, ...]) -> None:
    """One reservation settle (complete or release) in its transaction."""
    session = ctx.db()
    with session.transaction():
        session.execute(sql, params)  # type: ignore[arg-type]


def _complete_idempotent(ctx: Context, key: str, payload: Payload, code: int) -> None:
    stored = {name: value for name, value in payload.items() if name != "idempotent_replay"}
    stored["_exit_code"] = code
    _idempotent_write(
        ctx,
        "UPDATE idempotency_keys SET outcome_json = ? WHERE key = ?",
        (json.dumps(stored, default=str), key),
    )


def _release_idempotent(ctx: Context, key: str) -> None:
    _idempotent_write(
        ctx, "DELETE FROM idempotency_keys WHERE key = ? AND outcome_json = ''", (key,)
    )


# Bounded: a process serves one command table in production and a
# handful in tests, so the cache keeps the most recent few tables
# instead of growing with every table a caller ever builds.
_PARSER_CACHE_LIMIT = 4
_PARSER_CACHE: dict[tuple[Command, ...], argparse.ArgumentParser] = {}


def _emit_refusal(settings: Settings, payload: Payload) -> None:
    """Render a refusal; a closed stderr pipe must not mask its code."""
    with contextlib.suppress(BrokenPipeError):
        emit(settings, payload, error=True)


def _refusal_outcome(settings: Settings, payload: Payload, code: int) -> int:
    """The refusal envelope once: render, record, answer the code."""
    _emit_refusal(settings, payload)
    record_command("refused")
    return code


def dispatch(commands: Sequence[Command], argv: Sequence[str]) -> int:
    # Building 250+ argparse subparsers per invocation dominates runtime;
    # cache by the immutable command table itself, never by object id
    # (a freed list's id can be reused by a different table).
    table_key = tuple(commands)
    parser = _PARSER_CACHE.get(table_key)
    if parser is None:
        parser = build_parser(commands)
        _PARSER_CACHE[table_key] = parser
        while len(_PARSER_CACHE) > _PARSER_CACHE_LIMIT:
            _PARSER_CACHE.pop(next(iter(_PARSER_CACHE)))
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
    # Settings, logging and error-tracking setup run inside the
    # envelope: a bad log level or DSN is unusable environment with
    # a typed code and exit 2, never a traceback before dispatch.
    # The fallback settings keep the requested output shape for
    # rendering that refusal itself.
    settings = Settings(json_output=bool(args.json))
    ctx = Context(settings=settings, actor=str(getattr(args, "actor", "") or ""))
    values: dict[str, object] = {arg.name: getattr(args, arg.name) for arg in command.args}
    key = str(getattr(args, "idempotency_key", "") or "")
    try:
        settings = Settings.from_env(db=args.db, json_output=bool(args.json))
        ctx.settings = settings
        configure_logging(settings.log_level)
        init_sentry(settings.sentry_dsn)
        if command.needs_db:
            creating = command.path == ("init",)
            ctx.session = Session.connect(settings.db_path, create=creating)
            if not creating and ctx.session.schema_version() == 0:
                fail("db_not_initialised", "database has no schema; run init first")
            if not creating and command.path != ("health",):
                # Any drift from the shipped schema refuses typed:
                # running domain SQL against an older or newer shape
                # would answer from tables this build does not know.
                # Health stays reachable to report the drift itself.
                drifted = ctx.session.schema_version()
                if drifted != LATEST_VERSION:
                    fail(
                        "schema_drift",
                        f"database schema {drifted} does not match {LATEST_VERSION};"
                        " run init to migrate",
                        schema_version=drifted,
                        latest_schema=LATEST_VERSION,
                    )
        if command.needs_actor and command.path != ("init",):
            require_actor(ctx.db(), ctx.actor, command.permission)
            ctx.db().actor = ctx.actor
        if key and command.mutation:
            replay = _idempotent(ctx, command, values, key)
            if replay is not None:
                payload, code = replay if isinstance(replay, tuple) else (replay, 0)
                emit(settings, payload)
                record_command("replay")
                return code
        writes_before = ctx.session.committed_writes if ctx.session is not None else 0
        try:
            result = command.handler(ctx, values)
        except BaseException:
            # Release only when nothing committed: a pre-commit
            # refusal rolled back whole, so a corrected retry is
            # safe. After a commit the reservation stays pending and
            # replay refuses for reconciliation instead of re-applying.
            committed = ctx.session is not None and ctx.session.committed_writes != writes_before
            if key and command.mutation and not committed:
                _release_idempotent(ctx, key)
            raise
        payload, code = result if isinstance(result, tuple) else (result, 0)
        payload = {str(k): jsonable(v) for k, v in payload.items()}
        if key and command.mutation:
            # Any returned payload completes the record, whatever its
            # exit code: the handler answered and may have mutated.
            _complete_idempotent(ctx, key, payload, code)
        emit(settings, payload)
        record_command("ok" if code == 0 else "negative")
        get_logger().info("command", command=command.name, outcome=code)
        return code
    except StitchError as exc:
        return _refusal_outcome(settings, exc.payload(), exc.exit_code)
    except sqlite3.Error as exc:
        # Locked/corrupt/missing-table databases are an unusable
        # environment, not a crash: stable code, envelope, exit 2.
        return _refusal_outcome(
            settings, unusable("db_error", f"database error: {exc}").payload(), 2
        )
    except BrokenPipeError:
        # A downstream reader closed the pipe (``| head``): the
        # answer was produced, so this is exit 0, and it must be
        # caught before OSError, its parent class.
        return 0
    except OSError as exc:
        return _refusal_outcome(
            settings, unusable("io_error", f"file error: {exc}").payload(), 2
        )
    finally:
        if ctx.session is not None:
            ctx.session.close()


_ALL_COMMANDS: list[Command] | None = None


def all_commands() -> list[Command]:
    global _ALL_COMMANDS
    if _ALL_COMMANDS is not None:
        return _ALL_COMMANDS
    from stitchledger.commands_analytics import analytics_commands
    from stitchledger.commands_core import core_commands
    from stitchledger.commands_domain import domain_commands
    from stitchledger.commands_entities import entity_commands
    from stitchledger.commands_ops import ops_commands
    from stitchledger.commands_planning import planning_commands
    from stitchledger.commands_round3 import round3_commands

    registry = Registry()
    registry.extend(core_commands())
    registry.extend(entity_commands())
    registry.extend(domain_commands())
    registry.extend(ops_commands())
    registry.extend(planning_commands())
    registry.extend(analytics_commands())
    registry.extend(round3_commands())
    names = [command.name for command in registry.commands]
    if len(names) != len(set(names)):
        fail("duplicate_command", "command table has duplicate paths")
    _ALL_COMMANDS = registry.commands
    return _ALL_COMMANDS


def main(argv: Sequence[str] | None = None) -> int:
    return dispatch(all_commands(), list(sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":
    raise SystemExit(main())
